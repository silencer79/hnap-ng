#!/usr/bin/env python3
"""mutanten.py – absichtliche Fehler (Mutanten) in ng/mac/src, die der Prüfstand ng/tb/mac_sim erkennen muss (C1.14;
C2.7: dazu 16 Mutanten für Wiederholung, Töne, Umordnung und äußere Schleife; C2 Teil 2: dazu 5 für die Regeln aus den
Messungen C2.1/C2.2 – RV nach pos, gemischtes Wort nur bis Stufe 2, Neuanfang mit rv 0, Pegelprobe, SR-Reihenfolge; C2.13:
dazu 8 für die Befunde des ersten Laufs – Vorrang der Anforderungen, Dringendes, Folge der Wiederholungen, Stellbefehle,
Frist H5, Plan ohne COMMIT, verlorener UL-Schlitz; C3.11: dazu 21 für die neue Anmeldung N1 – N14, den Kode T3 und die
Schalter aus der Luftprobe 3; C3.13: erster Lauf dieser 21 – zwei übersetzten nicht (c3_schwellen_t2, c3_sb_egal: der
Ersatz ließ einen Parameter bzw. eine Funktion ungenutzt), einer blieb unerkannt (c3_erstabfrage_aus, jetzt durch das
Szenario c3_tief14) – und dazu einer für den im Planer gefundenen Fehler der doppelten Rundsendung; C3-Nachtrag C3.14n:
dazu c3_tafel_wahl für die Wahl der Tontafel, erkannt im Szenario c3_tafel4 – 64 Mutanten), und Zusammenbau von
ergebnis.txt.
C3.11 hat außerdem zwei Anker des Bestands nachgezogen: c2_schleife_vz (der Schritt heißt seit dem Versuch vom
2026-11-29 03:48 schritt_falsch(bs); der alte Anker kam nicht mehr vor) und c2_sr_folge (neue SR-Tafel ohne die Töne
neben der Bandmitte).

Je Mutant: Kopie von ng/mac/src nach build/mut/<name>/, eine Textstelle ersetzt (der Anker muss genau einmal vorkommen,
sonst gilt der Mutant als "Anker fehlt" und der Lauf als FEHL), übersetzt mit denselben Schaltern wie das Makefile
(gcc -std=c99 -O2 -Wall -Wextra -Werror) zusammen mit den unveränderten Quellen des Prüfstands, gelaufen mit
dci_vektoren.txt. Erkannt = mindestens ein Prüfpunkt schlägt an (Zeile "  FEHL …") und das Programm endet mit
"NG_TB_RESULT mac_sim FAIL". Seit C2.13 gilt ein Mutant, der nicht übersetzt, in die Zeitgrenze läuft oder ohne
Ergebniszeile abbricht, als NICHT erkannt (bis dahin zählte das als erkannt): verlangt ist der fehlgeschlagene Prüfpunkt.
Der Ordner jedes Mutanten wird gleich nach seinem Lauf gelöscht, am Ende build/mut (Baureste).

Aufruf (aus dem Makefile, Ziel all): python3 mutanten.py <lauf.txt> <ergebnis.txt>
  lauf.txt     Ausgabe des unveränderten Laufs (letzte Zeile NG_TB_RESULT …)
  ergebnis.txt Lauf ohne seine letzte Zeile + Abschnitt "14 Mutanten" + NG_TB_RESULT mac_sim PASS|FAIL checks=N failed=M
               (N = Prüfpunkte des Laufs + je Mutant einer; M = Fehler des Laufs + nicht erkannte Mutanten)
Exit-Code 0 nur bei PASS.
C3.13: die Mutanten laufen in bis zu MUT_JOBS Strängen nebeneinander (Umgebung MUT_JOBS = 1 … 4, Vorgabe 4 – die Regel
des Rechners: höchstens vier Bauten nebeneinander, je ein gcc-Aufruf ohne -j); die Zeilen in ergebnis.txt stehen in der
Reihenfolge der Tafel. Gemessen 2026-11-29 auf der VM: je Mutant rund 5 s gcc und 3,6 s Lauf mit "-k"; alle 62 mit vier
Strängen in rund 2,5 min statt rund 9 min nacheinander (Zahlen des Abschlusslaufs im Kopf des Makefiles).
"""
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.abspath(os.path.join(HIER, "..", "..", "mac", "src"))
BAU = os.path.join(HIER, "build", "mut")
MAC_C = ["ngm_dci.c", "ngm_pdu.c", "ngm_se.c", "ngm_plan.c", "ngm_harq.c", "ngm_bs.c", "ngm_ue.c", "ngm_regel.c",
         "ngm_tafeln.c"]
TB_C = ["phy_ersatz.c", "hd_pruefer.c", "tap_ersatz.c", "main.c"]
CFLAGS = ["-std=c99", "-O2", "-Wall", "-Wextra", "-Werror"]

# (Name, Datei, Anker, Ersatz, was falsch ist)
MUTANTEN = [
    ("regel_d0", "ngm_plan.c",
     "        if (k == 0u) return !pz->sperre_d0[u];", "        if (k == 0u) return 1;",
     "Planer gibt D0 auch dem UE, das U2 von K − 1 sendet (Halbduplex)"),
    ("regel_d2_u0", "ngm_plan.c",
     "        return nutzer_von(pz, pz->ul_bel[k - 2u]) != u;", "        return 1;",
     "Planer gibt D2/D3 auch dem UE, das im selben Unterrahmen U0/U1 sendet (Halbduplex)"),
    ("regel_c_aus", "ngm_plan.c",
     "    if (pz->hat_dl[u]) return 0;                            /* Regel (c) */", "",
     "Regel (c) aus: wer DL bekommt, bekommt auch U2/U3"),
    ("klasse_verschoben", "ngm_plan.c",
     "ngm_bs_plan_von(bs, sfz_ziel - 1u);", "ngm_bs_plan_von(bs, sfz_ziel - 2u);",
     "Klasse und Sperren aus UL K − 2 statt K − 1 (um einen Unterrahmen verschoben)"),
    ("sf0_u1", "ngm_plan.c",
     "        pz.ul_frei[1] = 0;\n", "",
     "U1 in Unterrahmen 0 vergeben (sendet über Sync-Info DL 59 … 62)"),
    ("folgenummer", "ngm_pdu.c",
     "s->sn = (uint16_t)((s->sn + 1u) & 0x3FFu);", "s->sn = (uint16_t)((s->sn + 2u) & 0x3FFu);",
     "Segmentzähler zählt um 2 weiter"),
    ("anfang_bit", "ngm_pdu.c",
     "unsigned anfang = (s->off == 0u) ? 1u : 0u,", "unsigned anfang = 1u,",
     "jedes Segment trägt das Anfang-Bit"),
    ("anmeldung_ohne_kennung", "ngm_ue.c",
     "if (a.kennung == ue->ra_letzte && a.ek >= NGM_EK_MIN", "if (a.ek >= NGM_EK_MIN",
     "UE nimmt jede Anmeldeantwort an, nicht nur die mit der Kennung seines Bursts"),
    ("anlaufsperre_aus", "ngm_bs.c",
     # Anker 2026-12-02 nachgezogen: die Bedingung steht seit C3.11 in in_anlauf() (der alte Anker kam nicht mehr vor)
     "    return !bs->gestartet || (int32_t)(sfz - bs->start_sfz) < (int32_t)bs->cfg.anlauf_sf;",
     "    return (void)sfz, !bs->gestartet;",
     "neu gestartete BS nimmt sofort Anmeldungen an (EK doppelt vergeben)"),
    ("inaktiv_nie", "ngm_bs.c",
     "> (int32_t)NGM_INAKTIV_SF) {", "> (int32_t)(10u * NGM_INAKTIV_SF)) {",
     "BS entfernt stumme Nutzer erst nach 2000 statt 200 Unterrahmen"),
    ("zeitlage_vorzeichen", "ngm_regel.c",
     "if (z->mittel > (double)NGM_TAU_FENSTER_HI) schritt = 8;", "if (z->mittel > (double)NGM_TAU_FENSTER_HI) schritt = -8;",
     "Zeitlage-Regelung stellt bei zu später Ankunft in die falsche Richtung"),
    ("dci_generator", "ngm_dci.c",
     "strom[0][t] = (uint8_t)paritaet7(sr & 0x6Du);", "strom[0][t] = (uint8_t)paritaet7(sr & 0x6Cu);",
     "Steuerwort: Generator 0x6D des Kodes T2 falsch"),
    # ---- C2 (C2.7): Wiederholung, Töne, Umordnung, äußere Schleife
    ("c2_klasse_kt", "ngm_plan.c",
     "            pz->klasse[u] = (pz->klasse[u] == NGM_KU) ? NGM_KTU : NGM_KT;\n", "",
     "Planer nimmt Klasse KT nicht an: Worte in SE0/SE1 an ein UE, das in T2 sendet"),
    ("c2_regel_a", "ngm_plan.c",
     "        if (pz->art_eb[u] && d3v) pz->sperre_u2[u] = 1;     /* Regel (a): sonst KTU in K + 1 */\n", "",
     "Regel (a) aus: U2 nach D3 im Vorgänger (das UE wird KTU)"),
    ("c2_art_b_wie_e", "ngm_plan.c",
     "        pz->art_b[u] = (a1 == NGM_QART_B || a2 == NGM_QART_B) ? 1u : 0u;\n", "        pz->art_b[u] = 0;\n",
     "Planer behandelt Art B wie E: D3 und danach D0 … D2 (Regel g: Bündel über zwei Worte)"),
    ("c2_art_f_d2", "ngm_plan.c",
     "        if (pz->ton && (z->wechsel || pz->art_f[u]) && k >= 2u) return 0;   /* Art F, Wechselblock: nur D0, D1 */\n",
     "", "Art F bekommt auch D2/D3 (dort quittiert sie nicht)"),
    ("c2_ndi_bleibt", "ngm_harq.c",
     "    q->ndi = (uint8_t)(q->ndi ^ 1u);                        /* H2: ein neuer Block schaltet das NDI um */\n", "",
     "ein neuer Block schaltet das NDI nicht um (der Empfänger hält ihn für eine Wiederholung)"),
    ("c2_abbruch_nie", "ngm_harq.c",
     "    if (!wiederholbar || q->n_s >= NGM_HARQ_SEND_MAX) {     /* H5: vier Sendungen mit Nachweis ohne Erfolg */",
     "    if (!wiederholbar) {",
     "kein Abbruch nach vier Sendungen mit Nachweis (H5)"),
    ("c2_doppel_liefern", "ngm_ue.c",
     "            if (ue->gel_ok[pr] && ue->gel_ndi[pr] == ndi) { /* dasselbe NDI wie der gelieferte Block: nicht noch einmal */",
     "            if (0) {",
     "UE liefert den Block einer Wiederholung nach verpasster Quittung noch einmal (H7)"),
    ("c2_ul_neu_statt_wdh", "ngm_ue.c",
     "        if (q->bekannt && q->ndi == ndi) {                  /* gemerktes NDI: den abgelegten Block noch einmal senden */",
     "        if (0) {",
     "UE baut bei unverändertem NDI einen neuen Block statt der Wiederholung (H3)"),
    ("c2_rv_null", "ngm_ue.c",
     "    uint8_t rv = NGM_RV_WERT[d->rv & 3u];                   /* die RV steht im Wort (C2-Naht §0 Nr. 3) */",
     "    uint8_t rv = 0;",
     "UE sendet jede UL-Wiederholung mit RV 0 statt der RV des Worts"),
    ("c2_sr_nie", "ngm_ue.c",
     "        ue->sr_pegel = 1;                                   /* Anforderung: UE_TON.sr über die Andockschicht */",
     "        ue->sr_pegel = 0;",
     "UE setzt nie eine Anforderung (SR): UL-Zugriff nur über die Abfrage"),
    ("c2_umordnen_aus", "ngm_pdu.c",
     "    if (ab >= 512u || n > NGM_BLOCK_MAX || ablage_suchen(e, sn) >= 0) {", "    if (1) {",
     "Umordnung legt nichts ab: ein Segment hinter einer Lücke wird verworfen"),
    ("c2_frist_nie", "ngm_pdu.c",
     "<= (int32_t)NGM_UMORDNEN_SF) break;   /* Frist H11 */", "<= (int32_t)(1000u * NGM_UMORDNEN_SF)) break;   /* Frist H11 */",
     "Umordnung gibt eine Lücke nie verloren (Frist 12 000 statt 12 Unterrahmen)"),
    ("c2_quittung_ton", "ngm_bs.c",
     "ok[i] = (uint8_t)ton_q(n, t, 2u * (unsigned)x->schlitz, n_max, vw);   /* Ton 2q */",
     "ok[i] = (uint8_t)ton_q(n, t, 2u * (unsigned)x->schlitz + 2u, n_max, vw);   /* Ton 2q */",
     "BS liest für Schlitz q den Quittungston des Schlitzes q + 1"),
    ("c2_schleife_vz", "ngm_bs.c",
     "        n->d_dl = begrenzen(n->d_dl - schritt_falsch(bs));", "        n->d_dl = begrenzen(n->d_dl + schritt_falsch(bs));",
     "äußere DL-Schleife hebt Δ auch nach einem falschen Block"),
    ("c2_neuanfang_aus", "ngm_bs.c",
     "    q->platz_neu = 1;\n", "",
     "BS beginnt den Pufferplatz nach einer Sendung ohne Signal nicht neu (H12)"),
    ("c2_platz_leck", "ngm_bs.c",
     "    ul_platz_frei(bs, q);\n    ngm_harq_erfolg(&n->harq_ul, proz);", "    ngm_harq_erfolg(&n->harq_ul, proz);",
     "BS gibt den Pufferplatz eines zugestellten UL-Blocks nicht frei"),
    # ---- C2 Teil 2: Regeln aus den Messungen C2.1/C2.2 (C2-Naht H4, H12, H17)
    ("c2_rv_nach_ns", "ngm_harq.c",
     "    unsigned n = q->pos;                                    /* H4 (C2.1): nach pos, nicht nach n_s */",
     "    unsigned n = q->n_s;",
     "RV-Index nach n_s statt nach pos: nach rv 0 im gemischten Wort folgt rv 3 statt rv 2 (H4)"),
    ("c2_gemischt_immer", "ngm_plan.c",
     "(stufe <= NGM_GEMISCHT_MAX_STUFE && bytes > 0u && stufe <= stufe_jetzt)", "(bytes > 0u && stufe <= stufe_jetzt)",
     "Wiederholung im gemischten Wort bei jeder Stufe statt nur bis Stufe 2 (H4)"),
    ("c2_neuanfang_rv", "ngm_bs.c",
     "    if (NGM_NEUANFANG_RV0) q->pos = 0;                      /* H12 (C2.1): das Wort mit RX_DESC.neu = 1 trägt RV-Index 0 */\n",
     "",
     "nach einem Neuanfang des Pufferplatzes läuft die RV-Folge weiter: rv 2 oder rv 3 in einen leeren Puffer (H12)"),
    ("c2_pegelprobe_aus", "ngm_bs.c",
     "    if (!n->snr_ul_ok || n_max == 0u) return 1;", "    if (1) return 1;",
     "BS nimmt jeden erkannten Quittungston ohne Pegelprobe (H17)"),
    ("c2_sr_folge", "ngm_tafeln.c",
     "{ 8, 42, 9, 43, 27, 41, 38, 40, 37, 14, 11, 35, 25, 36, 26, 16, 13, 10 };",
     "{ 8, 9, 42, 43, 27, 41, 38, 40, 37, 14, 11, 35, 25, 36, 26, 16, 13, 10 };",
     "SR-Töne nicht in der Reihenfolge von H17 vergeben (zweiter Nutzer bekommt Ton 9 statt 42)"),
    # ---- C2.13: was der erste Lauf gefunden hat (Kopf von ngm_plan.c und ngm_bs.c) und die Störungen des PHY-Ersatzes
    ("c2_sr_vorrang", "ngm_plan.c",
     "if (bs->n[u].belegt && bs->n[u].sr_offen && bs->n[u].puffer == 0u) versuchen(pz, Z_NUTZER, NGM_UL, u);",
     "if (bs->n[u].belegt && bs->n[u].sr_offen) versuchen(pz, Z_NUTZER, NGM_UL, u);",
     "jede Anforderung (SR) bekommt Vorrang, auch wenn die BS den Pufferstand des Nutzers kennt (der DL verhungert)"),
    ("c2_anmeld_wartet", "ngm_plan.c",
     "        if (bs->anmeld_n && (int32_t)(pz->K - bs->anmeld[0].sfz) >= (int32_t)ANMELD_DRINGEND)\n"
     "            versuchen(pz, Z_ANMELD, NGM_DL, 0);\n",
     "",
     "eine Anmeldeantwort wartet beliebig lange hinter den Wiederholungen (die Antwortfrist des UE läuft ab)"),
    ("c2_dringend_aus", "ngm_plan.c",
     "            int32_t alter_max = (int32_t)ABFRAGE_DRINGEND - 1;",
     "            int32_t alter_max = 0x7FFFFFF0;",
     "keine dringende Abfrage: ein Nutzer, der AL3 braucht, bekommt hinter den Wiederholungen kein Wort"),
    ("c2_wdh_reihenfolge", "ngm_plan.c",
     "                    int32_t alter = (int32_t)(pz->K - q->sfz_erst);",
     "                    int32_t alter = (int32_t)(NGM_NUTZER_MAX - u) + 0 * (int32_t)q->stufe;",
     "Wiederholungen in fester Nutzerfolge statt nach dem Alter des Blocks (die hinteren Nutzer verhungern)"),
    ("c2_ta_stapeln", "ngm_bs.c",
     "        if (bs->cfg.harq_en && ngm_se_wartet(&n->se, NGM_SE_NACHF)) {",
     "        if (0) {",
     "BS gibt neue Stellbefehle der Zeitlage, obwohl der vorige noch nicht angekommen ist (sie stauen sich)"),
    ("c2_harq_frist_nie", "ngm_harq.c",
     "    return (int32_t)(sfz_ziel - q->sfz_erst) > (int32_t)NGM_HARQ_FRIST_SF;",
     "    return (int32_t)(sfz_ziel - q->sfz_erst) > (int32_t)(1000u * NGM_HARQ_FRIST_SF);",
     "kein Abbruch nach der Frist von 12 Unterrahmen (H5): ein Block ohne Nachweis wird endlos wiederholt"),
    ("c2_plan_weg_neu", "ngm_bs.c",
     "                    if (e->neu) x->platz_neu = 1u;\n", "",
     "nach einem Plan ohne COMMIT, dessen RX_DESC neu = 1 trug, beginnt die nächste Sendung den Platz nicht neu (H12)"),
    ("c2_verloren_ohne_neu", "ngm_bs.c",
     "        bs->st.ul_verloren++;\n        ul_neuanfang(q);\n", "        bs->st.ul_verloren++;\n",
     "nach einem verlorenen UL-Schlitz (W5.verloren) beginnt die BS den Pufferplatz nicht neu (H12)"),
    # ---- C3.11: neue Anmeldung (C3-Naht §13 N1 – N14), Kode T3, Schalter aus der Luftprobe 3
    ("c3_t3_polynom", "ngm_dci.c",
     "        s3[2][t] = (uint8_t)paritaet7(reg & 0x57u);", "        s3[2][t] = (uint8_t)paritaet7(reg & 0x5Fu);",
     "Kode T3: drittes Polynom 0x57 falsch (Ring von Steuerwort, Systemblock und Anfrage)"),
    ("c3_nullblock", "ngm_dci.c",
     "    return block != 0u && crc_msb(block >> 16, 48u, 0x1021u, 16u) == (unsigned)(block & 0xFFFFu);",
     "    return crc_msb(block >> 16, 48u, 0x1021u, 16u) == (unsigned)(block & 0xFFFFu);",
     "der Systemblock aus lauter Nullen gilt als gültig (C3-Naht §0 Nr. 20)"),
    ("c3_schwellen_t2", "ngm_dci.c",
     "    if (kode != NGM_KODE_T3) return ngm_al_schwelle(klasse, al);",
     "    if (kode != NGM_KODE_T3 + 1u) return ngm_al_schwelle(klasse, al);",   # C3.13: "if (1)" ließ kode ungenutzt (-Werror)
     "mit dem Kode T3 gelten weiter die Schwellen T2 (N14)"),
    ("c3_ring_t2", "ngm_plan.c",
     "        if (bs->cfg.kode_t3) (void)ngm_dci_ring_t3(ngm_dci_block(nutz, z->kennung), s->ring);   /* C3 (N14): 108 bit */",
     "        if (0) (void)ngm_dci_ring_t3(ngm_dci_block(nutz, z->kennung), s->ring);",
     "der Planer legt mit kode_t3 den Ring T2 in den Plan (ring_l sagt 108)"),
    ("c3_ta_soll", "ngm_regel.c",
     "    int ta9 = 8 * rach_timing + tau8 - NGM_TAU_SOLL;       /* C3-Naht §2.5: L8 − Soll */",
     "    int ta9 = 8 * rach_timing + tau8;",
     "Zeitvorhalt der Anmeldung ohne das Soll −4/8: die Zeitlage liegt danach in −4 … +3 statt −8 … −1"),
    ("c3_ta_abrunden", "ngm_regel.c",
     "    int t = (ta8 >= 0) ? (ta8 + 4) / 8 : 0;", "    int t = (ta8 >= 0) ? ta8 / 8 : 0;",
     "das UE rundet den Zeitvorhalt ab statt zum nächsten Abtastwert (Zeitlage −4 … +3)"),
    ("c3_sb_rahmen", "ngm_bs.c",
     "    s.rahmen = (uint8_t)((K >> 3) & 0xFFu);", "    s.rahmen = (uint8_t)(K & 0xFFu);",
     "Systemblock trägt den Unterrahmen statt der Rahmennummer (N1)"),
    ("c3_ra_offen_immer", "ngm_bs.c",
     "    s.ra_offen = (frei && !in_anlauf(bs, K)) ? 1u : 0u;", "    s.ra_offen = (frei || !in_anlauf(bs, K)) ? 1u : 0u;",
     "Systemblock meldet auch in der Anlaufsperre ra_offen = 1, solange ein Nutzerplatz frei ist (N1, N3)"),
    ("c3_n9_aus", "ngm_bs.c",
     "        if (!n->belegt || n->gehoert || n->kennung24 != kennung) continue;", "        if (1) continue;",
     "eine wiederholte Kennung bekommt einen neuen Nutzer und eine neue EK (N9)"),
    ("c3_frist_nie", "ngm_bs.c",
     "            (int32_t)(sfz_ziel - n->antwort_sfz) > (int32_t)NGM_ANMELD_FRIST_SF + 1) {",
     "            (int32_t)(sfz_ziel - n->antwort_sfz) > 100000) {",
     "ein Nutzer ohne richtiges UL-Paket bleibt nach der Antwort bis zur Inaktivität stehen (N10)"),
    ("c3_anfrage_crc", "ngm_bs.c",
     "    if (!a->crc_ok || a->verloren) {                        /* N8; der Block aus lauter Nullen kommt schon so vom PL */",
     "    if (a->verloren) {",
     "die BS nimmt auch eine Anfrage mit crc_ok = 0 an (N8)"),
    ("c3_sb_egal", "ngm_ue.c",
     "        if (!sb_gilt(ue, sfz) || !ue->sb.ra_offen) {        /* N3 b: kein gültiger Systemblock mit ra_offen = 1 */",
     "        if (0 && (!sb_gilt(ue, sfz) || !ue->sb.ra_offen)) {",   # C3.13: "if (0)" allein ließ sb_gilt ungenutzt (-Werror)
     "das UE sendet den RA-Burst auch ohne gültigen Systemblock und bei ra_offen = 0 (N3 b)"),
    ("c3_sb_ewig", "ngm_ue.c",
     "    return ue->sb_da && alter >= 0 && alter <= (int32_t)(NGM_SB_GILT_RAHMEN * NGM_SF_JE_RAHMEN);",
     "    return ue->sb_da && alter >= 0;",
     "ein gelesener Systemblock gilt unbegrenzt statt 16 Rahmen (N2)"),
    ("c3_kennung_je_burst", "ngm_ue.c",
     "    if (ue->ra_serie == 0u || ue->ra_serie >= NGM_RA_SERIE_MAX) {   /* N6: neue Serie – neue Kennung, v wieder 0 */",
     "    if (1) {",
     "das UE zieht für jeden Burst eine neue Kennung (N6; N9 kann nie greifen)"),
    ("c3_erstabfrage_aus", "ngm_plan.c",
     "                    if (alter >= (int32_t)ERSTABFRAGE_DRINGEND) {", "                    if (0) {",
     "die erste Abfrage nach der Anmeldeantwort ist nicht dringend: unter Last scheitern neue Nutzer an der Frist N10"),
    ("c3_frei_grenze", "ngm_plan.c",
     "    if (bs->cfg.abfrage_frei && pz->nutzerzahl && pz->nutzerzahl <= (unsigned)bs->cfg.abfrage_frei && !pz->frei_da &&",
     "    if (bs->cfg.abfrage_frei && pz->nutzerzahl && !pz->frei_da &&",
     "freie Abfrage ohne die Grenze der Nutzerzahl (Luftprobe 3, Befund 4)"),
    ("c3_frei_aus", "ngm_plan.c",
     "            if (!bs->n[u].belegt || pz->hat_ul[u] || pz->hat_dl[u] || pz->aus[u][NGM_UL] || pz->pfl[u][NGM_UL] >= 0)\n"
     "                continue;\n",
     "            if (1) continue;\n",
     "die freie Abfrage wird nie vergeben: UL-Rahmen aus der Ruhe warten wieder auf den Anforderungston"),
    ("c3_leer_frist", "ngm_bs.c",
     "            if (q->zustand == NGM_HZ_FAELLIG && ngm_harq_frist(q, K - (uint32_t)q->leer_sf)) {",
     "            if (q->zustand == NGM_HZ_FAELLIG && ngm_harq_frist(q, K)) {",
     "UL-Sendungen ohne Signal verlängern die Frist H5 nicht: Abbruch wie in C2 (Luftprobe 3, Befund 6)"),
    ("c3_leer_grenze", "ngm_bs.c",
     "    if (q->n_leer > bs->cfg.ul_leer_max) {                  /* die eigene, großzügige Grenze: jetzt aufgeben */",
     "    if (0) {",
     "die eigene Grenze der Sendungen ohne Signal greift nie (Befund 6)"),
    ("c3_gemischt_aus", "ngm_plan.c",
     "                if (!neu_b && bs->cfg.wdh_gemischt && stufe < (unsigned)bs->cfg.wdh_gemischt && h->p[pflicht].n_s <= 1u &&",
     "                if (0 && bs->cfg.wdh_gemischt && stufe < (unsigned)bs->cfg.wdh_gemischt && h->p[pflicht].n_s <= 1u &&",
     "wdh_gemischt wirkt nicht: über Stufe 2 nie ein gemischtes Wort (Luftprobe 3, Befund 3)"),
    ("c3_gemischt_stufe", "ngm_plan.c",
     "                if (!neu_b && bs->cfg.wdh_gemischt && stufe < (unsigned)bs->cfg.wdh_gemischt && h->p[pflicht].n_s <= 1u &&",
     "                if (!neu_b && bs->cfg.wdh_gemischt && h->p[pflicht].n_s <= 1u &&",
     "wdh_gemischt ohne die Stufengrenze: gemischte Worte auch über der eingestellten Stufe"),
    # ---- C3.13: Fehler des Planers, gefunden mit anderer Saat (Kopf von ngm_plan.c, Abschnitt C3.13)
    ("c3_rund_doppelt", "ngm_plan.c",
     "            if (pz->z[g].art == art) return 0;\n", "            if (pz->z[g].art == art && art != Z_RUND) return 0;\n",
     "zwei Worte an die Rundsendung 0xFFFF in einem Unterrahmen, wenn auswahl nach einer zurückgenommenen Zuteilung "
     "ein zweites Mal läuft (Regel f)"),
    # ---- C3-Nachtrag C3.14n: Wahl der Tontafel (C3-Naht A2; Szenario c3_tafel4, Prüfpunkte Tontafel und "SR-Töne aus der Tafel")
    ("c3_tafel_wahl", "ngm_bs.c",
     "    const uint8_t *folge = ngm_tafel_sr_folge(bs->cfg.tontafel, &zahl);",
     "    const uint8_t *folge = ngm_tafel_sr_folge(NGM_TONTAFEL_3, &zahl);",
     "die BS vergibt auch mit Tontafel 4 die SR-Töne der Tafel 3 (18 statt 22, davon 8 der in Tafel 4 gesperrten Töne 35 … 43)"),
    # ---- C4m: Anmeldung mit leisem Beginn (Kopf ngm_ue.c "ra_leise"; Szenarien c4_ra_nah, c4_ra_fern, Einzelprüfung Anmeldeantwort)
    ("c4m_nie_leise", "ngm_ue.c",
     "    return ue->cfg.fein && ue->cfg.ra_neu && ue->cfg.ra_leise;", "    return 0 && ue->cfg.fein && ue->cfg.ra_neu && ue->cfg.ra_leise;",
     "das UE sendet trotz ra_leise jede Anfrage mit voller Leistung: nahe UE übersteuern die BS und melden sich nie an"),
    ("c4m_immer_leise", "ngm_ue.c",
     "        ue->ra_leise_naechste = leise ? 0u : 1u;", "        ue->ra_leise_naechste = 1u;",
     "das UE wechselt nie auf die volle Leistung: ferne UE melden sich nie an"),
    ("c4m_ohne_ruhe", "ngm_ue.c",
     "    ue->ra_frei_ab = sfz + NGM_SF_JE_RAHMEN * NGM_RA_LEISE_RUHE_RAHMEN;", "    ue->ra_frei_ab = sfz;",
     "die Anfrage geht im selben Rahmen hinaus, in dem ihre Leistung gestellt wird"),
    ("c4m_bs_anlass", "ngm_bs.c",
     "    const unsigned anfrage_db = (anlass & 2u) ? NGM_RA_LEISE_DB : 0u;", "    const unsigned anfrage_db = 0u * anlass;",
     "die BS rechnet die Dämpfung der leisen Anfrage nicht ein: die Antwort stellt das UE 36 dB zu laut"),
    ("c4m_antwort_5bit", "ngm_se.c",
     "    x->pegel = (unsigned)((w >> 10) & 0x1Fu) | ((unsigned)(w & 3u) << 5);", "    x->pegel = (unsigned)((w >> 10) & 0x1Fu);",
     "das UE liest das Feld Leistung der Anmeldeantwort nur mit 5 bit"),
]


def lauf_mutant(name, datei, alt, neu):
    ziel = os.path.join(BAU, name)
    shutil.rmtree(ziel, ignore_errors=True)
    shutil.copytree(SRC, os.path.join(ziel, "src"))
    pfad = os.path.join(ziel, "src", datei)
    with open(pfad, encoding="utf-8") as f:
        text = f.read()
    if text.count(alt) != 1:
        return None, "Anker kommt %d-mal vor" % text.count(alt), []
    with open(pfad, "w", encoding="utf-8") as f:
        f.write(text.replace(alt, neu))
    prog = os.path.join(ziel, "mac_sim")
    cmd = (["gcc"] + CFLAGS + ["-I" + os.path.join(ziel, "src"), "-I" + HIER, "-o", prog]
           + [os.path.join(ziel, "src", c) for c in MAC_C] + [os.path.join(HIER, c) for c in TB_C] + ["-lm"])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:                                   # C2.13: kein Prüfpunkt hat angeschlagen → nicht erkannt
        return False, "übersetzt nicht: " + (r.stderr.strip().splitlines() or ["?"])[0][:120], []
    try:
        r = subprocess.run([prog, os.path.join(HIER, "dci_vektoren.txt"), "-k"], capture_output=True, text=True,
                           timeout=120, cwd=HIER)                # -k: ohne die Messreihe Teil 13 (kein Prüfpunkt der MAC)
    except subprocess.TimeoutExpired:
        return False, "Zeitüberschreitung nach 120 s", []
    zeilen = r.stdout.splitlines()
    letzte = zeilen[-1] if zeilen else ""
    fehl = [z.strip() for z in zeilen if z.startswith("  FEHL")]
    m = re.match(r"NG_TB_RESULT mac_sim (PASS|FAIL) checks=(\d+) failed=(\d+)", letzte)
    if not m:
        return False, "Abbruch ohne Ergebniszeile (Exit %d)" % r.returncode, fehl
    return m.group(1) == "FAIL" and bool(fehl), "%s Prüfpunkte schlagen an" % m.group(3), fehl


def lauf_und_weg(eintrag):
    """ein Mutant samt Aufräumen seines Ordners (läuft in einem Strang; die Arbeit machen gcc und mac_sim als Prozesse)"""
    name, datei, alt, neu, _ = eintrag
    try:
        return lauf_mutant(name, datei, alt, neu)
    finally:
        shutil.rmtree(os.path.join(BAU, name), ignore_errors=True)


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    with open(sys.argv[1], encoding="utf-8") as f:
        lauf = f.read().splitlines()
    m = re.match(r"NG_TB_RESULT mac_sim (PASS|FAIL) checks=(\d+) failed=(\d+)", lauf[-1] if lauf else "")
    if m:
        checks, failed, kopf = int(m.group(2)), int(m.group(3)), lauf[:-1]
    else:
        checks, failed, kopf = 1, 1, lauf + ["  FEHL lauf             Lauf ohne Ergebniszeile"]
    aus = kopf + ["14 Mutanten: absichtliche Fehler in einer Kopie von ng/mac/src (mutanten.py), jeder muss mindestens "
                  "einen Prüfpunkt zum Fehlschlag bringen (nicht übersetzt, Zeitüberschreitung oder Abbruch zählt nicht)"]
    os.makedirs(BAU, exist_ok=True)
    try:
        jobs = max(1, min(4, int(os.environ.get("MUT_JOBS", "4"))))
    except ValueError:
        jobs = 4
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        ergebnisse = list(pool.map(lauf_und_weg, MUTANTEN))  # Reihenfolge der Tafel
    for (name, datei, alt, neu, text), (erkannt, info, fehl) in zip(MUTANTEN, ergebnisse):
        checks += 1
        gut = bool(erkannt)
        if not gut:
            failed += 1
        erste = ""
        if fehl:
            erste = "; zuerst: " + re.sub(r"\s+", " ", fehl[0][5:])[:150]
        aus.append("  %-4s %-16s %-22s %s (%s): %s%s" % ("gut" if gut else "FEHL", "mutant", name, text, datei,
                                                       "erkannt, " + info if gut else "NICHT erkannt – " + info, erste))
        print(aus[-1], flush=True)
    shutil.rmtree(BAU, ignore_errors=True)
    aus.append("NG_TB_RESULT mac_sim %s checks=%d failed=%d" % ("FAIL" if failed else "PASS", checks, failed))
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write("\n".join(aus) + "\n")
    print(aus[-1])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
