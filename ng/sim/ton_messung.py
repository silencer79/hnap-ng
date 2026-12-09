#!/usr/bin/env python3
"""ton_messung.py – Messprogramm der Tonsymbole T1/T2 von HNAP-NG (Meilenstein C2) mit dem Festkommamodell ton_fest.py:
Fehlalarm, verpasster Ton und falsche Quittung gegen Es/N0, Frequenzablage, Zeitversatz, Zahl und Pegel gleichzeitiger
Sender und Schwund, Festkomma gegen Gleitkomma und die Wahl der Schwellen (NG_TON) – vor dem RTL von ng_ton_det.
Dazu der Prüfvektorsatz für ng/tb/ton (Arbeitspaket C2.2, ng/fpga/einbau_plan_c.md §5.2; C2-Naht §4.5 Nr. 3, 4).
Ausgaben: ng/sim/ergebnis/ton_c2.txt (eine Tabelle je Frage, Tafeln für die MAC, letzte Zeile „SCHLUSS …“),
ng/sim/ergebnis/ton_c2.tsv (eine Zeile je Messpunkt), ng/sim/ergebnis/ton_c2_punkte.json (Zählungen je Messpunkt; die
Läufe in Teilen tragen hier zusammen, die Auswertung liest nur diese Datei).

Aufrufe (immer mit OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1; die vollen Läufe sind schwer und
gehören der Bauspur, gestartet in der Slice nach CLAUDE.md, vorher pgrep-Prüfung und df -h /, jeder Befehl unter 600 s):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
      PYTHONDONTWRITEBYTECODE=1 timeout 590 python3 <HNAP_ROOT>/ng/sim/ton_messung.py --teile D
                                               ein Teil (oder mehrere: --teile A,B,C,F), 4 Prozesse; die Zählungen
                                               kommen in ton_c2_punkte.json, danach wird ton_c2.txt aus ALLEN dort
                                               gespeicherten Punkten neu geschrieben
  python3 ton_messung.py --auswerten           nur ton_c2.txt und ton_c2.tsv aus ton_c2_punkte.json neu schreiben (< 10 s)
  … --gitter                                   nur die Punkte mit Schwellengitter (Teil H) neu messen (≈ 80 s)
  … --auswerten --vorgabe C16,XN,XM --speicher S --aus A
                                               Speicher einer anderen NG_TON-Vorgabe auswerten (z. B. 113,42,60 für
                                               ergebnis/ton_c2_punkte_plan.json → ton_c2_plan.txt)
  python3 ton_messung.py --schnell             Probelauf: Faktor 0,01 auf alle Zählungen, 1 Prozess
  python3 ton_messung.py --vektoren ORDNER [--zahl N]
                                               Prüfvektorsatz: ton_fest.pruefvektoren(1, N) (Vorgabe N = 16) und die
                                               Zusatzfälle von C2.2 (vektor_zusatz, unten), geschrieben mit
                                               ton_fest.schreibe_vektoren (Format im Kopf von ton_fest.py)
  Schalter: --prozesse N (1 … 4, Vorgabe 4; --schnell 1) | --faktor F (Zählungen × F, Vorgabe 1) | --teile A,B,…
            (nur diese Teile; Vorgabe alle) | --aus DATEI (statt ergebnis/ton_c2.txt) | --speicher DATEI (statt
            ergebnis/ton_c2_punkte.json) | --lauf L (anderer Zufall)
  Reihenfolge der vollen Messung (C2.2, je Befehl unter 600 s): --teile D (237 s); --teile E,H (136 s); --teile A,B,C,F
  (178 s); --teile L,R,S (237 s) – Wanduhr am 2026-11-28 mit 4 Prozessen, Höchstwert 161 MB je Aufruf (/usr/bin/time).

Zufall: fester Startwert je Messpunkt aus (20261128, CRC32 des Punktschlüssels, Lauf); gleicher Aufruf = gleiche Zahlen.
Gespeichert wird je (Faktor, Lauf, Punktschlüssel) mit den NG_TON-Vorgaben, unter denen gemessen wurde (Feld ng_ton;
ohne Feld = Plan 113/42/60); ausgewertet werden nur Punkte mit den aktuellen Vorgaben von ton_fest. Ein neuer Lauf
desselben Punkts ersetzt den alten. Der vollständige Stand mit den Plan-Vorgaben 113/42/60 liegt in
ergebnis/ton_c2_plan.txt, ton_c2_plan.tsv, ton_c2_punkte_plan.json (C2.2, vor der Umstellung der Vorgaben).

================================================================================================== Entscheidungen C2.2
  1. NG_TON-Vorgabe 128/36/60 (0x003C_2480) statt 113/42/60 (Plan §3, C2-Naht §6: 0x003C_2A71): die Plan-Vorgabe
     verfehlt das Ziel des Plans §5.2 (Fehlalarm zwischen zwei Sendern ±100 Hz ≤ 3e-3 bis +20 dB: 7,7e-3 bei +6 dB,
     ton_c2_plan.txt Teil L). Regel H (unten) mit 2σ-Reserve; XM bleibt 60, weil XM 50 bei 30 dB Pegelunterschied
     39 % des schwächsten Senders verpasst (Spalte E0 Δ30). Kosten: Schwelle +0,30 … +0,35 dB (Teil B), ein SR-Ton
     15 dB unter seinem belegten Nachbarplatz wird zu 1,6 % verpasst (H2; mit XN 42: 6e-5).
  2. Vergleich mit steuer.txt:20-21 auf denselben Symbolen mit den Plan-Schwellen (c = 7,06 wie steuer.py, Zähler
     v_p) – nur bei gleicher Schwelle sagt der Vergleich etwas über das Festkomma.
  3. Teil B auf den Trägern von steuer.py (Töne 0 … T − 1), nicht auf den Quittungstönen 0, 2, 4, 6, 8 (die nutzt Teil C).
  4. Zeitlage in Achteln über eine bandbegrenzte Verschiebung der Sendewellen (_verzoegere), nicht in ton_fest.kanal
     (dort nur ganze Abtastwerte); ton_fest bleibt unverändert.
  5. Pegelprobe (Teil M) und SR-Vergabereihenfolge sind Vorschläge an die MAC (C2.7), gemessen hier; ng_ton_det und
     ton_fest ändern sich dadurch nicht.

================================================================================================== Bedingungen (alle Teile)
  Kette: Sender ton_fest S-T1 … S-T3 (s16 mit W1 und G33), Kanal ton_fest.kanal (je Sender Pegel, Ablage, ganzzahliger
  Versatz, Schwund der Strecke, Rauschen, feste Verstärkung der BS, Begrenzung auf s16), Empfänger ton_fest E-T1 … E-T10
  (Festkomma, Register NG_TON = Vorgabe aus ton_fest: C16_VORGABE, XN_VORGABE, XM_VORGABE) und daneben gleit_erkenne auf
  denselben s16-Werten. Es/N0 je Datenzelle wie leiter.txt/steuer.txt; „Es/N0 eines Senders“ = Pegel des Senders gegen
  das Rauschen (ein Ton hat dann Es/N0 + 10·log10(44/n) dB je Platz). Tonsymbol T2 mit leeren Nachbarsymbolen (UL
  29/31); T1 wird in Teil D mit einem fremden UL-Datensender in UL 13/15 nachgebildet. Versatz „z“ = zufällig −1 oder 0
  Abtastwerte (Mitte des sauberen Bereichs −2 … +1, ton_fest-Kopf; die Zeitlageregel der BS hält −8 … 0 Achtel, Plan §6).
  Rauschbezug: 8 gleitende UL-Referenzen je Tonsymbol (ton_fest.bezug_gleitend, Annahme gegen den Ring), Vorgabe REF
  mit Es/N0 +10 dB und ±30 Hz Ablage (Plan §0 Nr. 5: die UL-Ablage wird auf ±30 Hz gehalten).
  Verstärkung der BS: Effektivwert 4096 für die Summe der Nennleistungen aller Sender (größter Pegel) und der Referenz
  (fest je Versuch; am Gerät läuft die BS ohne AGC mit fester Verstärkung, fpga_ng/sw/hnap_ng_main.c:207, -g 22).
  Zählgrößen: „verpasst“ = gesendeter Ton nicht erkannt; „Fehlalarm“ = leerer Ton erkannt (je Ton und je Symbol: mind.
  einer der leeren Töne); „falsche Quittung“ = Quittungsressource q ohne gesendeten Ton (weder 2q noch 2q + 1), aber
  erkannt – Art B/F: Ton 2q oder 2q + 1 („f.Q“), Art E: nur Ton 2q („f.Q E“) (C2-Naht §10 H6); „falsche SR“ = freier
  SR-Platz ohne Sender erkannt; Abstand = Zahl der FFT-Plätze zum nächsten gesendeten Ton (über die Mitte k = ±1: 2).
  1-%-Schwelle: Es/N0, bei der die Verfehlrate 1 % unterschreitet, log-linear zwischen den Punkten (wie steuer_messung).

================================================================================================== Teile und Zählungen (voll)
  A  Fehlalarm im Rauschen und Rauschbezug: kein Sender; Referenzen REF +10/+30 dB (±30 Hz), +30 dB (±100 Hz), 0 dB,
     −3 dB, nur Rauschen ohne Regel (Plan wörtlich), nur Rauschen nach 8 guten Referenzen mit Ring-Regel bzw. mit der
     verworfenen Regel PG ≥ 2·PU; Eingangspegel 64/512/8192 statt 4096. 12 Punkte × 200 000 Symbole.
  B  Verpasster Ton: ein Sender mit T = 1 … 5 Tönen auf den Trägern von steuer.py Teil T (Töne 0 … T − 1 = Träger 0,
     13, 26, 39, 8 – gleiche Träger wie ST:20-21, damit der Vergleich gilt), Ablage ±100 Hz, Versatz −2 … +2 (wie
     steuer.txt:189-190), Es/N0 −10 … +8 dB in 1-dB-Schritten. 95 Punkte × 20 000.
  C  Frequenzablage: T = 1 und 5 (Töne 0, 2, 4, 6, 8), Ablage 0, ±30, ±100, ±300 Hz, Versatz z, Es/N0 −8 … +8 dB (2 dB).
     72 Punkte × 20 000.
  D  Lecken und falsche Quittung: alle 4 Quittungsressourcen leer (NACK); 4 starke Sender mit je einem SR-Ton auf dem
     freien SR-Platz 2 FFT-Plätze neben je einem Quittungsträger (Träger 15, 28, 19, 36 neben 13, 26, 21, 34 – die
     ungünstigste erlaubte Lage, Plan §1.1); D1 Es/N0 der starken 10/20/30/40 dB × Ablage 0/±30/±100/±300 Hz, Versatz
     z; D2 30 dB, ±30 Hz, Versatz −4, −3, −2, +1 … +4; D3 (T1) ein UL-Datensender in UL 13/15 mit 30 dB, Versatz 0,
     ±1, ±2, ±4, dazu mit 10/20/40 dB (Versatz 0) und auf der Strecke (20 und 34 dB ±8 dB, Zeitlage −9 … +2 Achtel,
     ±100 Hz gleichverteilt: der eigene Datensender des UE um T1). 35 Punkte × 200 000.
  E  Mehrere Sender: n = 1, 2, 4, 8; Sender 0 … min(n, 4) − 1 quittieren je eine Ressource gebündelt (Art B: ACK mit
     90 %, sonst nichts), Sender ab 4 senden einen SR-Ton auf zufälligen freien SR-Plätzen; Sender 0 (der schwächste)
     mit Es/N0 0 dB, die anderen gleichverteilt bis Δmax = 0/10/20/30 dB darüber; Ablage gleichverteilt ±30 bzw. ±100 Hz;
     Versatz z. Dazu Sender 0 bei −3 dB (Δmax 20). 36 Punkte × 100 000.
  F  Schwund 30/90 Hz (SCHWUND der Strecke, je Sender eigene Phase): F1 verpasst für T = 1 und 5, Es/N0 −6 … +20 dB
     (2 dB), ±30 Hz, Versatz z; F2 E mit n = 4, Δmax 10 dB, ±30 Hz. 58 Punkte × 20 000 bzw. 100 000.
  G  Festkomma gegen Gleitkomma: aus allen Punkten (verschiedene Entscheidungen je Ton) und den Schwellen aus B, C, F.
  H  Schwellen: Gitter C16 ∈ {104, 113, 120, 128, 136} × XN ∈ {255 (aus), 48, 42, 36, 32} × XM ∈ {255 (aus), 70, 60,
     50}, ausgewertet auf denselben Symbolen von A (REF +10 dB), B (T = 1, −4 dB), D1 (30 dB bei ±100 und ±300 Hz),
     E (n = 4, Δmax 20, ±100 Hz), L (leer, ±100 Hz, +2 … +20 dB), H1 (ein starker SR-Ton 30 dB, ±100 Hz, auf Träger 16
     zwischen den freien SR-Plätzen 15 und 17; 200 000 Symbole) und H2 (SR-Ton auf Träger 15 mit 0 dB neben einem SR-Ton
     auf Träger 16 mit +15 dB, ±100 Hz; 100 000), zur Kenntnis E (n = 4, Δmax 30), D1 20 dB ±100 Hz, D3 30 dB und D3
     Strecke 34 dB; die Tabelle H entsteht, wenn alle diese Punkte im Speicher stehen. ENTSCHEIDUNGSREGEL (C2.2):
     (1) Grenzen mit der oberen 2σ-Grenze (k + 2·√(k + 1))/n der Zählung: P_FA im Rauschen ≤ 1,25e-3 je Ton, falsche
     Quittung (D1 30 dB, ±100 Hz) ≤ 1e-4, falsche SR neben dem starken Ton (H1) ≤ 1e-3, Fehlalarm des leeren Tons
     zwischen zwei Sendern (L, ±100 Hz, +2 … +20 dB) ≤ 3e-3 (Plan §5.2); (2) unter den erfüllenden das größte XN (die
     Nachbarschwelle trifft nur SR-Töne mit belegtem Nachbarplatz; Quittungstöne haben nie belegte Nachbarn, Plan §1.1);
     (3) die kleinste Summe der Verfehlraten (B T = 1 bei −4 dB + schwächster Sender in E); (4) bei Gleichstand (2σ) die
     wenigsten Abweichungen vom Plan, dann der kleinere P_FA. Erfüllt keine Kombination (1), gilt die mit der kleinsten
     falschen Quittung.
  L  (neu in C2.2) Zwei Sender wie steuer.txt Teil T (ST:189-191, steuer_messung._ton_sender): je ein Ton auf Träger 9
     und 11 mit +3 dB, Versatz zufällig −2 … +2, Ablage ±100 bzw. ±30 Hz; „leer“: Träger 10 leer, Fehlalarm dort mit
     und ohne relative Schwellen (ohne = nur Kriterium A), Es/N0 −6 … +40 dB (2 dB), 48 Punkte × 100 000; „nachbar“:
     Träger 10 trägt einen Ton mit −3 dB, verpasst mit und ohne relative Schwellen, Es/N0 −8 … +8 dB, 18 Punkte × 20 000.
  R  (neu in C2.2) Rauschbezug aus EINER Referenz (füllt den leeren Ring, ton_fest E-T4) gegen acht gleitende: je
     Bedingung der Referenz (REF +10 dB ±30 Hz, −3 dB ±30 Hz, +30 dB ±100 Hz, +40 dB ±100 Hz, Strecke +34 dB und +10 dB
     mit ±8 dB Streuung, Ablage gleichverteilt ±100 Hz, Zeitlage −9 … +2 Achtel, Strecke +34 dB mit 25 % Referenzen
     ohne Signal) ein Ton (Ton 0) bei −4 dB mit ±100 Hz, Versatz −2 … +2: verpasst, Fehlalarm der 43 leeren Töne, κ.
     14 Punkte × 100 000.
  S  (neu in C2.2) Strecke vom 2026-11-28 (Funkversuche C1a/C1): ein UE, Ablage je Paket gleichverteilt ±100 Hz (Tonsymbol
     und jede Referenz unabhängig; gemessen −97 … +81 Hz), Zeitlage je Paket gleichverteilt −9 … +2 Achtel-Abtastwerte
     (ng/funk/c1_2026-11-28/ergebnis.txt:28; Bruchteile über eine bandbegrenzte Verschiebung der Sendewelle, unten
     _verzoegere), Pegel je Symbol gleichverteilt ±8 dB um den Mittelwert, unabhängig für das Tonsymbol und jede der 8
     gleitenden Referenzen (Schwund der Strecke: SNR je Unterrahmen ±8 dB), Referenzen von demselben UE mit demselben
     Mittelwert. Masken n = 1 … 5: (2) Art B D1 richtig; (0, 22) Art E D0 + SR; (0, 4, 22) D0, D2 + SR; (0, 4, 6, 22)
     C2-Naht §11 Nr. 4; (0, 2, 4, 6, 22) alle + SR. Mittleres Es/N0 −6 … +36 dB (2 dB). 110 Punkte × 20 000; dazu S25
     (25 % der Referenzen ohne Signal, UE hat die Zuteilung verfehlt; n = 1 und 5 bei 0, 10, 20, 34 dB, 8 × 20 000).

================================================================================================== C3.25 (nach der Luftprobe 3)
  Neue Teile N, J, K, U mit eigenem Punktsatz (punkte_c3), eigenem Speicher ergebnis/ton_c3_punkte.json und eigener
  Ausgabe ergebnis/ton_c3.txt (letzte Zeile „SCHLUSS C3 PASS|FAIL|UNVOLLSTÄNDIG …“); die Teile A … S oben und ihre
  Dateien ton_c2.* bleiben unberührt (nicht in einem Aufruf mischen). Tontafel 4 und Ring nach Regel 2 aus ton_fest.py
  (dort „Tafel 4“ und „Ring, Regel 2“); jeder Punkt rechnet Regel 1 (Stand C2) und Regel 2 auf denselben Referenzen und
  Symbolen. Modell aus LP3 (ng/funk/c2_2026-11-29/ergebnis.txt): starke Sender mit dem Eigenrauschen tf.EVM_LP3_DB
  (−33,8 dB je Datenzelle; Rechenweg im Kopf von ton_fest.py E-T11 und in der Ausgabe), Rauschbuckel des Empfängers
  tf.BUCKEL_LP3 (Rauschfaktor je |k| = 1 … 6 aus den Fehlmeldungen ohne UE; Rechenweg: buckel_aus_spur, Aufruf --buckel).
  Aufrufe (jeder Teil einzeln, 4 Prozesse, in der Slice wie oben, je unter 500 s):
      … timeout 590 python3 <HNAP_ROOT>/ng/sim/ton_messung.py --teile N
      … --teile J        … --teile K        … --teile U
      python3 ton_messung.py --c3 --auswerten    nur ton_c3.txt aus dem Speicher neu schreiben
      python3 ton_messung.py --buckel [DATEI]    Rauschfaktoren je Träger aus einer Mitschrift ohne Sender (Vorgabe
                                                 spur_ohne_ue_bs.txt von LP3), Vergleich mit tf.BUCKEL_LP3
  Kurzprobe der Schreibspur (ein Prozess, zwei Aufrufe unter 20 s; Ergebnis ergebnis/ton_c3_probe.txt):
      python3 ton_messung.py --teile N,J --prozesse 1 --faktor 0.05 --aus ergebnis/ton_c3_probe.txt \
          --speicher ergebnis/ton_c3_probe_punkte.json        (danach dasselbe mit --teile K,U)
  N  Nur Rauschen im Tonsymbol: Fehlalarm je Ton und Lage der Schwelle gegen den idealen Ring für Referenzen +20 … −6 dB,
     nur Rauschen, gemischt, starke mit Eigenrauschen (gleitender Ring, Vorlauf 8 Referenzen) und EINE Referenz nach dem
     Neubeginn. 13 Punkte × 200 000 Symbole.
  J  Pegelsprung: 8 Referenzen mit dem Pegel davor (wahres Es/N0 41 dB = gemessene 33,0 dB + 8 dB), k = 0 … 16 mit dem
     Pegel danach, dann vier Töne (0, 2, 4, 6) mit dem Pegel danach; Sprung −36,4 dB (LP3: −10 → −46 dB, 4,6 dB), dazu
     −20, −30, −40 dB und +36,4 dB. 15 Punkte × 20 000 Symbole (je Symbol 8 + k Referenzen).
  K  Schwacher neben starkem Sender (30 dB): stark 33, 35, 41 dB; Anteil starker Referenzen 0 / 0,5 / 0,875 / 0,97; der
     schwache sendet 1 Ton oder vier. 24 Punkte × 40 000 Symbole.
  U  Tontafel 4 mit dem Rauschbuckel (im Tonsymbol und in den Referenzen): Fehlalarm je Platz ohne Sender, ausgewertet
     je Ton für Tafel 3 und Tafel 4 (2 × 400 000); verpasster einzelner Quittungston je Tafel und Ton bei −4, −3, −2 dB
     (48 × 20 000); falsche Quittung in T1 neben einem UL-Datensender von 30, 34, 40 dB je Tafel (3 × 100 000);
     Nachbarton im Quittungspaar der Tafel 4 bei 10, 20, 30 dB (3 × 100 000).
  Prüfpunkte (Abschnitt P der Ausgabe): P_FA je Ton mit Regel 2 ≤ 1e-3 (obere 2σ-Grenze ≤ 1,25e-3) bei jeder Art von
     Referenzen; Referenzen ohne Signal verschieben die Schwelle höchstens ±0,3 dB; Regel 2 = Regel 1 bei REF +10 dB;
     nach −36 dB und einer schwachen Referenz verpasst Regel 2 höchstens 2 %, Regel 1 über 50 % (LP3); ein starker Sender
     hebt die Schwelle für den schwachen um höchstens 1 dB; Tafel 4 mit Buckel: Fehlalarm je Quittungston und je SR-Ton
     der ersten 20 der Vergabefolge ≤ 1e-3; verpasst je Quittungston gleichmäßig; falsche Quittung in T1 nicht häufiger
     als mit Tafel 3; Nachbarton im Quittungspaar ≤ 3e-3.
  Umfang voll: 108 Punkte, 6,22 Mio. Tonsymbole. Rechenzeit (S, aus der Kurzprobe mit Faktor 0,05 und einem Prozess:
     34 s für 311 000 Symbole, also rund 680 s Rechenzeit voll): mit 4 Prozessen N rund 60 s, J 45 s, K 20 s, U 50 s.

================================================================================================== Laufzeit
  Umfang voll: 508 Punkte, 26,88 Mio. Tonsymbole (A 2,4, B 1,9, C 1,44, D 7,0, E 3,6, F 1,32, H 0,3, L 5,16, R 1,4,
  S 2,36 Mio.); --schnell: Faktor 0,01, je Punkt mindestens 200.
  Gemessen am 2026-11-28 (C2.2, volle Messung): Rechenzeit der Punkte 3 108 s, 8 650 Symbole/s je Prozess (D 7 640,
  übrige 8 300 … 10 000), 4 Aufrufe mit 4 Prozessen zusammen 13 min Wanduhr; Spalte „s“ je Punkt in ton_c2.tsv.
"""
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../.."))
import json
import math
import os
import sys
import time
import zlib

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import ton_fest as tf                             # noqa: E402

AUS = os.path.join(HIER, "ergebnis", "ton_c2.txt")
SPEICHER = os.path.join(HIER, "ergebnis", "ton_c2_punkte.json")
SEED = 20261128
STAPEL = 2000
GITTER_C = (104, 113, 120, 128, 136)
GITTER_N = (255, 48, 42, 36, 32)
GITTER_M = (255, 70, 60, 50)
VORGABE = (tf.C16_VORGABE, tf.XN_VORGABE, tf.XM_VORGABE)
PLAN = (113, 42, 60)                              # Vorgabe des Plans §3 / C2-Naht §6 (NG_TON 0x003C_2A71)
Z = (-1, 0)                                       # Versatz „z“
REF_STD = dict(es_ref=10.0, cfo_hz=30.0)
ACHTEL_HEUTE = tuple(range(-9, 3))                # Zeitlage −9 … +2 Achtel (ng/funk/c1_2026-11-28/ergebnis.txt:28)
STREU_HEUTE = 8.0                                 # SNR je Unterrahmen ±8 dB (Funkversuche 2026-11-28)
CFO_HEUTE = ("u", 100.0)                          # UL-Ablage je Paket −97 … +81 Hz (Funkversuche 2026-11-28)
L_ZIEL, L_NACHB = 10, (9, 11)                     # Teil L: Träger wie steuer_messung._ton_sender
L_GITTER_ES = (2, 4, 6, 8, 10, 12, 16, 20)        # Teil L, ±100 Hz: Punkte mit Schwellengitter (Regel H: bis +20 dB)
S_MASKEN = {1: (2,), 2: (0, 22), 3: (0, 4, 22), 4: (0, 4, 6, 22), 5: (0, 2, 4, 6, 22)}
S_ES = tuple(range(-6, 37, 2))
B_ES = tuple(range(-10, 9))
ST_SCHWELLE = {1: -3.82, 2: -0.82, 3: 0.95, 4: 2.15, 5: 3.15}      # steuer.txt:20-21 (gleit, M = 176 als Gamma)
ST_LEER = {(100.0, 3e-3): 3.2, (100.0, 1e-2): 7.3, (30.0, 3e-3): 13.3, (30.0, 1e-2): 17.3}      # steuer.txt:191

K = np.array(tf.TRAEGER)
ABST = np.abs(K[:, None] - K[None, :]).astype(np.int8)              # FFT-Plätze zwischen Trägern i und j
Q_TON = np.array([[2 * q, 2 * q + 1] for q in range(4)])            # Töne der Quittungsressource q
Q_TR = tf.TON_TRAEGER[Q_TON]                                        # (4, 2) Träger
SR_TR = tf.TON_TRAEGER[list(tf.SR_FREI)]                            # Träger der freien SR-Plätze
D_STARK = (15, 28, 19, 36)                                          # Träger der starken SR-Töne in Teil D
H1_STARK, H1_NB = 16, (15, 17)
H2_SCHWACH, H2_DELTA = 15, 15.0                   # Teil H2: SR-Ton auf Träger 15 (0 dB) neben SR-Ton auf 16 (+15 dB)
assert all(int(tf.TRAEGER_TON[i]) in tf.SR_FREI for i in D_STARK + (H1_STARK,) + H1_NB + (H2_SCHWACH,))
assert int(tf.TRAEGER_TON[H2_SCHWACH - 1]) in tf.SR_GESPERRT      # anderer Nachbar von Träger 15 bleibt leer
KLASSEN = ("1", "2", "3-4", "5+")                                   # Abstand zum nächsten gesendeten Ton
PROBE_RAND = (6, 8, 10, 12, 14)                   # Pegelprobe: Ton zählt nur mit Pegel ≥ erwarteter Pegel − Rand (dB)
PROBE_ABS = (10, 12, 14, 16, 20, 26)              # Pegelprobe absolut (dB über dem Rauschen je Platz), Teil A
DB_44 = 10 * math.log10(44.0)                     # ein Ton: Es/N0 + 16,43 dB je Platz
GT_FELDER = ("fa", "verp", "verp0", "fq", "fsr_h1", "n_h1", "z_erk", "n_z")   # Inhalt eines Gittereintrags


# ---------------------------------------------------------------------------------------------------- Messpunkte
def _s(toene=None, zufall=False, pegel=0.0, cfo=("pm", 0.0), versatz=Z, p_an=1.0, schwund=0.0, rolle="test", q=None,
       achtel=None):
    return dict(toene=toene, zufall=zufall, pegel=pegel, cfo=cfo, versatz=versatz, p_an=p_an, schwund=schwund,
                rolle=rolle, q=q, achtel=achtel)


def _ref_heute(**kw):
    r = dict(modus="acht", pegel_rel=0.0, streu=STREU_HEUTE, cfo=CFO_HEUTE, achtel=ACHTEL_HEUTE)
    r.update(kw)
    return r


def punkte(faktor):
    """alle Messpunkte: dict(teil, schluessel, es, sender, daten, ref, regel, vorlauf, rms, n, gitter, ziel, zeile)"""
    P = []

    def neu(teil, schl, n, es, sender, daten=(), ref=REF_STD, regel=True, vorlauf=None, rms=4096.0, gitter=None,
            ziel=None, pegel_bezug=None, **zeile):
        P.append(dict(teil=teil, schluessel=schl, n=max(200, int(round(n * faktor))), es=es, sender=sender,
                      daten=list(daten), ref=ref, regel=regel, vorlauf=vorlauf, rms=rms, gitter=gitter, ziel=ziel,
                      pegel_bezug=pegel_bezug, zeile=zeile))

    nA = 200000
    for name, ref, regel, vl, rms in (
            ("REF +10 dB ±30 Hz", REF_STD, True, None, 4096.0),
            ("REF +30 dB ±30 Hz", dict(es_ref=30.0, cfo_hz=30.0), True, None, 4096.0),
            ("REF +30 dB ±100 Hz", dict(es_ref=30.0, cfo_hz=100.0), True, None, 4096.0),
            ("REF 0 dB ±30 Hz", dict(es_ref=0.0, cfo_hz=30.0), True, None, 4096.0),
            ("REF −3 dB ±30 Hz", dict(es_ref=-3.0, cfo_hz=30.0), True, None, 4096.0),
            ("Rauschen, ohne Regel (Plan)", None, False, None, 4096.0),
            ("Rauschen nach 8 REF, Ring-Regel", None, True, REF_STD, 4096.0),
            ("Rauschen nach 8 REF, PG≥2·PU", None, "pu2", REF_STD, 4096.0),
            ("REF −3 dB, PG≥2·PU", dict(es_ref=-3.0, cfo_hz=30.0), "pu2", None, 4096.0),
            ("Eingang 64 (REF +10 dB)", REF_STD, True, None, 64.0),
            ("Eingang 512 (REF +10 dB)", REF_STD, True, None, 512.0),
            ("Eingang 8192 (REF +10 dB)", REF_STD, True, None, 8192.0)):
        neu("A", ("A", name), nA, 0.0, [], ref=ref, regel=regel, vorlauf=vl, rms=rms,
            gitter="R" if name == "REF +10 dB ±30 Hz" else None, fall=name)
    for T in range(1, 6):
        for es in B_ES:
            neu("B", ("B", T, es), 20000, float(es), [_s(list(range(T)), cfo=("pm", 100.0), versatz=(-2, -1, 0, 1, 2))],
                gitter="V" if (T == 1 and es == -4) else None, T=T, esn0=es)
    toene = (0, 2, 4, 6, 8)
    for T in (1, 5):
        for f in (0.0, 30.0, 100.0, 300.0):
            for es in range(-8, 9, 2):
                neu("C", ("C", T, f, es), 20000, float(es), [_s(list(toene[:T]), cfo=("pm", f))], T=T, f=f, esn0=es)
    stark = [int(tf.TRAEGER_TON[i]) for i in D_STARK]
    for es_s in (10.0, 20.0, 30.0, 40.0):
        for f in (0.0, 30.0, 100.0, 300.0):
            g = None
            if es_s == 30.0 and f in (100.0, 300.0):
                g = "L%d" % int(f)
            if es_s == 20.0 and f == 100.0:
                g = "L20"
            neu("D", ("D1", es_s, f), 200000, 0.0, [_s([t], pegel=es_s, cfo=("pm", f), rolle="stark") for t in stark],
                gitter=g, gruppe="D1", es_s=es_s, f=f, v="z")
    for v in (-4, -3, -2, 1, 2, 3, 4):
        neu("D", ("D2", v), 200000, 0.0, [_s([t], pegel=30.0, cfo=("pm", 30.0), versatz=(v,), rolle="stark") for t in stark],
            gruppe="D2", es_s=30.0, f=30.0, v=v)
    for v in (0, 1, -1, 2, -2, 4, -4):
        neu("D", ("D3", v), 200000, 0.0, [], daten=[dict(pegel=30.0, versatz=v, cfo=("pm", 30.0))], gruppe="D3 (T1)",
            es_s=30.0, f=30.0, v=v, gitter="T" if v == 0 else None, pegel_bezug=30.0 + DB_44)
    for es_s in (10.0, 20.0, 40.0):
        neu("D", ("D3p", es_s), 200000, 0.0, [], daten=[dict(pegel=es_s, versatz=0, cfo=("pm", 30.0))], gruppe="D3 (T1)",
            es_s=es_s, f=30.0, v=0, pegel_bezug=es_s + DB_44)
    for es_s in (20.0, 34.0):                     # heutige Strecke: der eigene Datensender um T1 (U0/U1), ±8 dB
        neu("D", ("D3s", es_s), 200000, 0.0, [], daten=[dict(pegel=("u", es_s - STREU_HEUTE, es_s + STREU_HEUTE),
                                                             achtel=ACHTEL_HEUTE, cfo=CFO_HEUTE)],
            gruppe="D3 Strecke", es_s=es_s, f=100.0, v="−9…+2/8", gitter="TS" if es_s == 34.0 else None,
            pegel_bezug=es_s + DB_44)
    for n_s in (1, 2, 4, 8):
        for dmax in (0.0, 10.0, 20.0, 30.0):
            for f in (30.0, 100.0):
                snd = []
                for j in range(n_s):
                    pg = 0.0 if j == 0 else ("u", 0.0, dmax)
                    if j < 4:
                        snd.append(_s([2 * j], pegel=pg, cfo=("u", f), p_an=0.9, rolle="quitt", q=j))
                    else:
                        snd.append(_s(None, zufall=True, pegel=pg, cfo=("u", f), rolle="sr"))
                neu("E", ("E", n_s, dmax, f), 100000, 0.0, snd,
                    gitter=("W" if dmax == 20.0 else "W30") if (n_s == 4 and dmax in (20.0, 30.0) and f == 100.0) else None,
                    n_s=n_s, dmax=dmax, f=f, es0=0.0)
    for n_s in (2, 4, 8, 1):
        snd = []
        for j in range(n_s):
            pg = 0.0 if j == 0 else ("u", 0.0, 20.0)
            snd.append(_s([2 * j], pegel=pg, cfo=("u", 100.0), p_an=0.9, rolle="quitt", q=j) if j < 4 else
                       _s(None, zufall=True, pegel=pg, cfo=("u", 100.0), rolle="sr"))
        neu("E", ("E-3", n_s), 100000, -3.0, snd, n_s=n_s, dmax=20.0, f=100.0, es0=-3.0)
    for T in (1, 5):
        for fd in (30.0, 90.0):
            for es in range(-6, 21, 2):
                neu("F", ("F1", T, fd, es), 20000, float(es), [_s(list(toene[:T]), cfo=("pm", 30.0), schwund=fd)],
                    gruppe="F1", T=T, fd=fd, esn0=es)
    for fd in (30.0, 90.0):
        snd = [_s([2 * j], pegel=0.0 if j == 0 else ("u", 0.0, 10.0), cfo=("u", 30.0), p_an=0.9, rolle="quitt", q=j,
                  schwund=fd) for j in range(4)]
        neu("F", ("F2", fd), 100000, 0.0, snd, gruppe="F2", fd=fd, n_s=4, dmax=10.0, f=30.0)
    neu("H", ("H1",), 200000, 0.0, [_s([int(tf.TRAEGER_TON[H1_STARK])], pegel=30.0, cfo=("pm", 100.0), rolle="stark")],
        gitter="N")
    neu("H", ("H2",), 100000, 0.0, [_s([int(tf.TRAEGER_TON[H2_SCHWACH])], pegel=0.0, cfo=("pm", 100.0)),
                                    _s([int(tf.TRAEGER_TON[H1_STARK])], pegel=H2_DELTA, cfo=("pm", 100.0), rolle="stark")],
        gitter="NB")
    # ---------------------------------------------------------------------------------------------- L (C2.2)
    nb = [_s([int(tf.TRAEGER_TON[i])], pegel=3.0, versatz=(-2, -1, 0, 1, 2), rolle="stark") for i in L_NACHB]
    for f in (100.0, 30.0):
        for es in range(-6, 41, 2):
            snd = [dict(s, cfo=("pm", f)) for s in nb]
            neu("L", ("L", "leer", f, es), 100000, float(es), snd, ziel=[L_ZIEL],
                gitter=("Z%d" % es) if (f == 100.0 and es in L_GITTER_ES) else None, art="leer", f=f, esn0=es)
        for es in range(-8, 9, 2):
            snd = [dict(s, cfo=("pm", f)) for s in nb] + [_s([int(tf.TRAEGER_TON[L_ZIEL])], pegel=-3.0, cfo=("pm", f),
                                                              versatz=(-2, -1, 0, 1, 2))]
            neu("L", ("L", "nachbar", f, es), 20000, float(es), snd, ziel=[L_ZIEL], art="nachbar", f=f, esn0=es)
    # ---------------------------------------------------------------------------------------------- R (C2.2)
    for name, rf in (("REF +10 dB ±30 Hz", dict(es_ref=10.0, cfo=("pm", 30.0))),
                     ("REF −3 dB ±30 Hz", dict(es_ref=-3.0, cfo=("pm", 30.0))),
                     ("REF +30 dB ±100 Hz", dict(es_ref=30.0, cfo=("pm", 100.0))),
                     ("REF +40 dB ±100 Hz", dict(es_ref=40.0, cfo=("pm", 100.0))),
                     ("Strecke +34 dB", _ref_heute(es_ref=34.0)),
                     ("Strecke +10 dB", _ref_heute(es_ref=10.0)),
                     ("Strecke +34 dB, 25 % ohne Signal", _ref_heute(es_ref=34.0, p_leer=0.25))):
        for modus in ("eins", "acht"):
            r = dict(rf, modus=modus)
            neu("R", ("R", name, modus), 100000, -4.0, [_s([0], cfo=("pm", 100.0), versatz=(-2, -1, 0, 1, 2))], ref=r,
                fall=name, modus=modus)
    # ---------------------------------------------------------------------------------------------- S (C2.2)
    for n, m in S_MASKEN.items():
        for es in S_ES:
            neu("S", ("S", n, es), 20000, float(es), [_s(list(m), pegel=("u", -STREU_HEUTE, STREU_HEUTE), cfo=CFO_HEUTE,
                                                         achtel=ACHTEL_HEUTE)], ref=_ref_heute(), n_t=n, esn0=es,
                pegel_bezug=es + 10 * math.log10(44.0 / n))
    for n in (1, 5):
        for es in (0, 10, 20, 34):
            neu("S", ("S25", n, es), 20000, float(es), [_s(list(S_MASKEN[n]), pegel=("u", -STREU_HEUTE, STREU_HEUTE),
                                                           cfo=CFO_HEUTE, achtel=ACHTEL_HEUTE)],
                ref=_ref_heute(p_leer=0.25), n_t=n, esn0=es, pegel_bezug=es + 10 * math.log10(44.0 / n))
    return P


# ---------------------------------------------------------------------------------------------------- Wellen
_WELLEN = {}
_WFRAC = {}
_BANK = None
_WR = None
_WD = None


def _welle(toene):
    if toene not in _WELLEN:
        m = np.zeros(tf.NT, dtype=bool)
        m[list(toene)] = True
        _WELLEN[toene] = tf.welle_ton(m)
    return _WELLEN[toene]


def _verzoegere(w, d):
    """bandbegrenzte Verschiebung der Sendewellen w (K, L) komplex um d Abtastwerte (positiv = später) – FFT über 1024
    Werte mit je 256 Nullen davor; die Wellen beginnen und enden mit dem Ein- und Ausschwingen von G33, so dass kein
    Sprung am Rand entsteht. Ganzzahliges d = Verschiebung wie kanal(versatz)."""
    w = np.atleast_2d(w)
    L = w.shape[1]
    x = np.zeros((w.shape[0], 1024), dtype=np.complex128)
    x[:, 256:256 + L] = w
    f = np.fft.fftfreq(1024)
    y = np.fft.ifft(np.fft.fft(x, axis=1) * np.exp(-2j * np.pi * f * float(d))[None, :], axis=1)
    return y[:, 256:256 + L]


def _welle_frac(toene, achtel):
    """(len(achtel), 237): Tonwelle je Zeitlage in Achteln"""
    k = (toene, achtel)
    if k not in _WFRAC:
        b = _welle(toene)
        _WFRAC[k] = np.concatenate([_verzoegere(b, a / 8.0) for a in achtel], axis=0)
    return _WFRAC[k]


def _bank():
    """44 Wellen mit je einem Ton (Index = Ton)"""
    global _BANK
    if _BANK is None:
        _BANK = np.concatenate([_welle((t,)) for t in range(tf.NT)], axis=0)
    return _BANK


def _wr():
    global _WR, _WD
    if _WR is None:
        r = np.random.default_rng(SEED)
        _WR = tf.welle_ref(r, 16)
        _WD = tf.welle_daten(r, 16)
    return _WR, _WD


def _wr_frac(achtel):
    """(16·len(achtel), 237): Referenzwellen, Index = Variante·len(achtel) + Zeitlage"""
    k = ("ref", achtel)
    if k not in _WFRAC:
        wr, _ = _wr()
        _WFRAC[k] = np.stack([_verzoegere(wr, a / 8.0) for a in achtel], axis=1).reshape(-1, wr.shape[1])
    return _WFRAC[k]


def _wd_frac(achtel):
    """(16·len(achtel), 237): Wellen des fremden Datensenders um T1 (welle_daten), Index = Variante·len(achtel) + Lage"""
    k = ("daten", achtel)
    if k not in _WFRAC:
        _, wd = _wr()
        _WFRAC[k] = np.stack([_verzoegere(wd, a / 8.0) for a in achtel], axis=1).reshape(-1, wd.shape[1])
    return _WFRAC[k]


def _zahl(spez, rng, B):
    """Pegel/Ablage aus der Punktangabe: Zahl | ("pm", f) ±f | ("u", f) gleichverteilt ±f | ("u", a, b) in [a, b]"""
    if isinstance(spez, tuple):
        if spez[0] == "pm":
            return spez[1] * rng.choice([-1.0, 1.0], B)
        if spez[0] == "u" and len(spez) == 2:
            return rng.uniform(-spez[1], spez[1], B)
        return rng.uniform(spez[1], spez[2], B)
    return np.full(B, float(spez))


def _spitze(spez):
    if isinstance(spez, tuple) and spez[0] == "u" and len(spez) == 3:
        return spez[2]
    return float(spez) if not isinstance(spez, tuple) else 0.0


def _ref_basis(ref, es):
    return ref["es_ref"] - es if "es_ref" in ref else ref.get("pegel_rel", 0.0)


def bezug_spezial(rng, B, es, g, ref):
    """Rauschbezug für B Tonsymbole aus Referenzen mit eigener Verteilung (Teile R, S): ref = dict(modus "acht"
    (8 gleitende Referenzen wie bezug_gleitend, mit 16 Referenzen Vorlauf) | "eins" (je Symbol EINE Referenz, die den
    leeren Ring füllt), es_ref (absolut) oder pegel_rel (dB zum Es/N0 des Punkts), streu (±dB gleichverteilt je
    Referenz), cfo (Angabe wie _zahl), achtel (Zeitlagen in Achteln, gleichverteilt) oder versatz (ganze Abtastwerte),
    p_leer (Anteil ohne Signal), regel). → (Rauschbezug, nsum gleit (B,), Anteil angenommener Referenzen)"""
    acht = ref.get("modus", "acht") == "acht"
    vor = 16 if acht else 0
    R = B + (tf.N_REF - 1 + vor if acht else 0)
    wr, _ = _wr()
    achtel = ref.get("achtel")
    if achtel:
        bank = _wr_frac(tuple(achtel))
        idx = rng.integers(0, wr.shape[0], R) * len(achtel) + rng.integers(0, len(achtel), R)
        vers = 0
    else:
        bank = wr
        idx = rng.integers(0, wr.shape[0], R)
        vers = rng.choice(np.asarray(ref.get("versatz", (0,))), R)
    st = ref.get("streu", 0.0)
    pegel = _ref_basis(ref, es) + (rng.uniform(-st, st, R) if st else np.zeros(R))
    an = rng.random(R) >= ref.get("p_leer", 0.0)
    teile = [dict(w=bank, idx=idx, an=an, pegel_db=pegel, cfo_hz=_zahl(ref["cfo"], rng, R), versatz=vers,
                  schwund_hz=ref.get("schwund_hz", 0.0))]
    rr, ri, _ = tf.kanal(teile, es, rng, R, g)
    PU, e, PG = tf.bezug_ref(rr, ri, tf.B_SYM, mit_pg=True)
    nf = tf.gleit_bezug(rr + 1j * ri, tf.B_SYM)
    if acht:
        M, FF, N, AN, H = tf.ring_folge(PU, e, PG, ref.get("regel", True))
        sl = slice(tf.N_REF - 1 + vor, R)
        bz = tf.Rauschbezug.aus_ring(M[sl], FF[sl], N[sl])
        return bz, nf[H[sl]].sum(1), float(AN[vor:].mean())
    bz = tf.Rauschbezug(B)
    bz.neu(PU, e, PG)
    return bz, tf.N_REF * nf, 1.0


# ---------------------------------------------------------------------------------------------------- ein Stapel
def stapel(p, rng, B):
    """B Tonsymbole eines Messpunkts → dict mit Zählungen"""
    es = p["es"]
    wr, wd = _wr()
    teile = []
    gesendet = np.zeros((B, tf.NT), dtype=bool)                # je Träger
    schwach = np.zeros((B, tf.NT), dtype=bool)                 # Töne des Senders 0
    zuf = [j for j, s in enumerate(p["sender"]) if s["zufall"]]
    if zuf:
        pool = np.array([t for t in tf.SR_FREI])
        perm = np.argsort(rng.random((B, pool.size)), axis=1)
    for j, s in enumerate(p["sender"]):
        an = rng.random(B) < s["p_an"]
        if s["zufall"]:
            ton = pool[perm[:, zuf.index(j)]]
            w, idx = _bank(), ton
            tr = tf.TON_TRAEGER[ton]
            gesendet[np.arange(B), tr] |= an
            if j == 0:
                schwach[np.arange(B), tr] |= an
        else:
            if s.get("achtel"):
                w = _welle_frac(tuple(s["toene"]), tuple(s["achtel"]))
                idx = rng.integers(0, len(s["achtel"]), B)
            else:
                w, idx = _welle(tuple(s["toene"])), 0
            tr = tf.TON_TRAEGER[s["toene"]]
            gesendet[:, tr] |= an[:, None]
            if j == 0:
                schwach[:, tr] |= an[:, None]
        vers = 0 if s.get("achtel") else rng.choice(np.asarray(s["versatz"]), B)
        teile.append(dict(w=w, idx=idx, an=an, pegel_db=_zahl(s["pegel"], rng, B), cfo_hz=_zahl(s["cfo"], rng, B),
                          versatz=vers, schwund_hz=s["schwund"]))
    for d in p["daten"]:
        if d.get("achtel"):
            wdf = _wd_frac(tuple(d["achtel"]))
            idx = rng.integers(0, wd.shape[0], B) * len(d["achtel"]) + rng.integers(0, len(d["achtel"]), B)
            teile.append(dict(w=wdf, idx=idx, pegel_db=_zahl(d["pegel"], rng, B), cfo_hz=_zahl(d["cfo"], rng, B), versatz=0))
        else:
            teile.append(dict(w=wd, idx=rng.integers(0, wd.shape[0], B), pegel_db=_zahl(d["pegel"], rng, B),
                              cfo_hz=_zahl(d["cfo"], rng, B), versatz=d["versatz"]))
    ref = p["ref"]
    spezial = ref is not None and "modus" in ref
    pegel = [_spitze(s["pegel"]) for s in p["sender"]] + [_spitze(d["pegel"]) for d in p["daten"]]
    if spezial:
        pegel.append(_ref_basis(ref, es) + ref.get("streu", 0.0))
        rspez = vspez = None
    else:
        rspez = None if ref is None else dict(pegel_db=ref["es_ref"] - es, cfo_hz=ref["cfo_hz"])
        vl = p["vorlauf"]
        vspez = None if vl is None else dict(pegel_db=vl["es_ref"] - es, cfo_hz=vl["cfo_hz"])
        pegel += [x["pegel_db"] for x in (rspez, vspez) if x is not None]
    g = float(tf.agc(pegel, es, p["rms"]))
    sr, si, _ = tf.kanal(teile, es, rng, B, g)
    if spezial:
        bz, nsum, quote = bezug_spezial(rng, B, es, g, ref)
    else:
        bz, nsum, quote = tf.bezug_gleitend(rng, B, es, g, rspez, p["regel"], wr, True, vspez)
    Zf = tf.empfange_ton(sr, si, tf.ENDE, bz)
    Ef = tf.gleit_energie(sr + 1j * si, tf.ENDE)
    G = tf.gleit_erkenne(Ef, nsum)
    gl = Zf["gueltig"]
    ef, eg = Zf["erkannt"] & gl[:, None], G["erkannt"] & gl[:, None]
    af, ag = Zf["A"] & gl[:, None], G["A"] & gl[:, None]               # nur Kriterium A (ohne relative Schwellen)
    leer = ~gesendet & gl[:, None]
    ton = gesendet & gl[:, None]
    tz = schwach & gl[:, None]
    # Quittungsressourcen ohne gesendeten Ton
    q_leer = ~(gesendet[:, Q_TR[:, 0]] | gesendet[:, Q_TR[:, 1]]) & gl[:, None]
    q_f = (ef[:, Q_TR[:, 0]] | ef[:, Q_TR[:, 1]]) & q_leer
    q_g = (eg[:, Q_TR[:, 0]] | eg[:, Q_TR[:, 1]]) & q_leer
    q_e = ef[:, Q_TR[:, 0]] & q_leer
    sr_leer = leer[:, SR_TR]
    # Abstand jedes leeren Trägers zum nächsten gesendeten Ton
    dmin = np.where(gesendet[:, None, :], ABST[None], np.int8(99)).min(2)
    kl = [dmin == 1, dmin == 2, (dmin >= 3) & (dmin <= 4), dmin >= 5]
    fen = slice(tf.ENDE - 63, tf.ENDE + 1)
    kap = nsum / tf.M_RAUSCH / (tf.NFFT * 10 ** (-es / 10.0) * tf.NFFT / float(tf.NT) * g * g)
    c = dict(sym=B, sym_gueltig=int(gl.sum()), quote=quote * B, kappa=float(kap[gl].sum()),
             begrenzt=int(((np.abs(sr[:, fen]) >= 32767) | (np.abs(si[:, fen]) >= 32767)).sum()), werte=B * 64,
             n_ton=int(ton.sum()), v_f=int((ton & ~ef).sum()), v_g=int((ton & ~eg).sum()), v_a=int((ton & ~af).sum()),
             n_ton0=int(tz.sum()), v0_f=int((tz & ~ef).sum()), v0_g=int((tz & ~eg).sum()),
             n_leer=int(leer.sum()), fa_f=int((leer & ef).sum()), fa_g=int((leer & eg).sum()),
             fa_a=int((leer & af).sum()),
             sym_f=int((leer & ef).any(1).sum()), sym_g=int((leer & eg).any(1).sum()),
             n_q=int(q_leer.sum()), q_f=int(q_f.sum()), q_g=int(q_g.sum()), q_e=int(q_e.sum()),
             n_sr=int(sr_leer.sum()), sr_f=int((sr_leer & ef[:, SR_TR]).sum()), sr_g=int((sr_leer & eg[:, SR_TR]).sum()),
             fehl_f=int(((leer & ef).any(1) | (ton & ~ef).any(1) | q_f.any(1)).sum()),
             diff=int((ef != eg)[gl].sum()), n_ent=int(gl.sum()) * tf.NT)
    # dieselben Symbole mit den Schwellen des Plans (113/42/60 = c 7,06 wie steuer.py): Vergleich mit ST:20-22
    Zp = tf.erkenne(Zf["E"], Zf["e_t"], Zf["NS"], Zf["Fmax"], Zf["gueltig"], *PLAN)
    ep = Zp["erkannt"] & gl[:, None]
    c.update(v_p=int((ton & ~ep).sum()), fa_p=int((leer & ep).sum()))
    for j, m in enumerate(kl):
        c["n_k%d" % j] = int((leer & m).sum())
        c["fa_k%d" % j] = int((leer & m & ef).sum())
    zt = p.get("ziel")
    if zt:
        c.update(n_z=int(gl.sum()) * len(zt), z_f=int(ef[:, zt].sum()), z_a=int(af[:, zt].sum()),
                 z_g=int(eg[:, zt].sum()), z_ga=int(ag[:, zt].sum()))
    # Pegelprobe (Vorschlag für die MAC): ein erkannter Ton zählt nur, wenn sein Pegelbyte (0,5 dB über dem Rauschen je
    # Platz, ton_fest E-T10) mindestens 2·(erwarteter Pegel − Rand) ist; erwarteter Pegel = Es/N0 des UE (Mittel, der BS
    # aus den Datenschlitzen bekannt) + 10·log10(44/n)
    pt = np.zeros((B, tf.NT), dtype=np.int64)
    pt[:, tf.TON_TRAEGER] = Zf["pegel"]
    pb = p.get("pegel_bezug")
    schw = ([("qp_%d" % r, 2 * (pb - r)) for r in PROBE_RAND] if pb is not None else []) + \
        ([("qa_%d" % a, 2 * a) for a in PROBE_ABS] if p["teil"] in ("A", "R") else [])
    for name, thr in schw:
        e = ef & (pt >= thr)
        c[name] = int(((e[:, Q_TR[:, 0]] | e[:, Q_TR[:, 1]]) & q_leer).sum())
        c["v" + name] = int((ton & ~e).sum())
        c["f" + name] = int((leer & e).sum())
    if p["gitter"]:
        lam_e, lam_sn, delta, lmax = Zf["lam_e"], Zf["lam_sn"], Zf["delta"], Zf["lam_max"]
        sn0 = Zf["sn"] == 0
        A = {cc: delta > int(tf.schwelle_abs(cc)) for cc in GITTER_C}
        N = {xn: sn0 | (lam_e + int(tf.schwelle_rel(xn)) >= lam_sn) for xn in GITTER_N}
        M = {xm: lam_e + int(tf.schwelle_rel(xm)) >= lmax[:, None] for xm in GITTER_M}
        gt = {}
        for cc in GITTER_C:
            for xn in GITTER_N:
                am = A[cc] & N[xn] & gl[:, None]
                for xm in GITTER_M:
                    e = am & M[xm]
                    gt[(cc, xn, xm)] = (int((leer & e).sum()), int((ton & ~e).sum()), int((tz & ~e).sum()),
                                        int(((e[:, Q_TR[:, 0]] | e[:, Q_TR[:, 1]]) & q_leer).sum()),
                                        int((leer[:, list(H1_NB)] & e[:, list(H1_NB)]).sum()),
                                        int(leer[:, list(H1_NB)].sum()),
                                        int(e[:, zt].sum()) if zt else 0, int(gl.sum()) * len(zt) if zt else 0)
        c["gitter"] = gt
    return c


def _addiere(a, b):
    for k, v in b.items():
        if k == "gitter":
            g = a.setdefault("gitter", {})
            for kk, vv in v.items():
                g[kk] = tuple(x + y for x, y in zip(g.get(kk, (0,) * len(vv)), vv))
        else:
            a[k] = a.get(k, 0) + v
    return a


def lauf_punkt(arg):
    p, lauf = arg
    rng = np.random.default_rng([SEED, zlib.crc32(repr(p["schluessel"]).encode()), lauf])
    t0 = time.time()
    c, n = {}, 0
    while n < p["n"]:
        B = min(STAPEL, p["n"] - n)
        _addiere(c, stapel(p, rng, B))
        n += B
    c["zeit"] = time.time() - t0
    return p["schluessel"], c


# ---------------------------------------------------------------------------------------------------- Speicher
def _skey(faktor, lauf, schl):
    return "%g|%d|%r" % (faktor, lauf, tuple(schl))


def speicher_lesen(pfad):
    if not os.path.isfile(pfad):
        return {}
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def speicher_schreiben(pfad, sp):
    os.makedirs(os.path.dirname(os.path.abspath(pfad)), exist_ok=True)
    tmp = pfad + ".neu"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sp, f, ensure_ascii=False, indent=0, sort_keys=True)
    os.replace(tmp, pfad)


def _zu_json(c):
    d = {k: v for k, v in c.items() if k != "gitter"}
    if "gitter" in c:
        d["gitter"] = {"%d,%d,%d" % k: list(v) for k, v in c["gitter"].items()}
    return d


def _aus_json(d):
    c = {k: v for k, v in d.items() if k != "gitter"}
    if "gitter" in d:
        c["gitter"] = {tuple(int(x) for x in k.split(",")): tuple(v) for k, v in d["gitter"].items()}
    return c


def ergebnisse(P, sp, faktor, lauf):
    R = {}
    for p in P:
        k = _skey(faktor, lauf, p["schluessel"])
        if k in sp and list(sp[k].get("ng_ton", PLAN)) == list(VORGABE):
            R[p["schluessel"]] = _aus_json({a: b for a, b in sp[k].items() if a != "ng_ton"})
    return R


# ---------------------------------------------------------------------------------------------------- Auswertung
def rate(k, n):
    return k / n if n else float("nan")


def fr(k, n, w=8):
    """Rate als Text; 0 Treffer → „<x“ mit x = 1/n (obere Grenze grob)"""
    if not n:
        return "-".rjust(w)
    if k == 0:
        return ("<%.0e" % (1.0 / n)).rjust(w)
    return ("%.2e" % (k / n)).rjust(w)


def schwelle(xs, rs, ziel=0.01):
    """kleinste Es/N0, ab der die Rate unter ziel bleibt (log-linear interpoliert); None ohne Einschluss"""
    pts = sorted(zip(xs, rs))
    for (x0, r0), (x1, r1) in zip(pts, pts[1:]):
        if r0 > ziel >= r1:
            if r1 <= 0:
                r1 = ziel / 10.0
            return x0 + (math.log10(ziel) - math.log10(r0)) / (math.log10(r1) - math.log10(r0)) * (x1 - x0)
    return None


def anstieg(xs, rs, ziel):
    """kleinste Es/N0, ab der eine steigende Rate ziel übersteigt (log-linear zwischen dem letzten Punkt ≤ ziel und dem
    ersten darüber); None, wenn sie im Bereich nie darüber steigt"""
    pts = sorted(zip(xs, rs))
    for (x0, r0), (x1, r1) in zip(pts, pts[1:]):
        if r0 <= ziel < r1:
            r0 = max(r0, ziel / 10.0)
            return x0 + (math.log10(ziel) - math.log10(r0)) / (math.log10(r1) - math.log10(r0)) * (x1 - x0)
    if pts and pts[0][1] > ziel:
        return pts[0][0]
    return None


def fz(x, f="%+.2f"):
    return (f % x) if x is not None else "  –  "


def _c_feld(werte):
    return "{ " + ", ".join(("%.2e" % v) if v > 0 else "0.0" for v in werte) + " }"


def bericht(P, R, kopf, aus):
    w = []
    tsv = []

    def zeile(*a):
        w.append(" ".join(str(x) for x in a))

    def get(*schl):
        return R.get(tuple(schl))
    zeile(kopf)
    zeile("Modell ng/sim/ton_fest.py (Festkomma, Register Vorgabe C16 %d, XN %d, XM %d) und Gleitkomma-Bezug auf denselben "
          "s16-Werten; Bedingungen im Kopf von ng/sim/ton_messung.py." % VORGABE)
    zeile("Raten: Treffer/Anzahl; „<x“ = kein Treffer bei 1/x Versuchen. fest = Festkomma (RTL-Vorschrift), gleit = Bezug.")
    schluss = {}
    pruef = []
    st_log = os.path.join(HIER, "ergebnis", "ton_fest_selbsttest.log")
    if os.path.isfile(st_log):
        letzte = [z.strip() for z in open(st_log, encoding="utf-8") if z.startswith("TON_FEST ")]
        if letzte:
            pruef.append(("ton_fest.py --selbsttest (ergebnis/ton_fest_selbsttest.log)", letzte[-1].startswith("TON_FEST PASS"),
                          letzte[-1]))
    # ------------------------------------------------------------------------------------------------ A
    if any(k[0] == "A" for k in R):
        zeile("")
        zeile("A  Fehlalarm im Rauschen (kein Sender) und Rauschbezug: κ = Bezug/wahres Rauschen (gleit), Gamma = (1 + c·κ/176)^−176")
        zeile("   %-34s %9s %8s %7s %9s %9s %9s %9s %9s %9s %9s %9s %8s" % (
            "Fall", "Symbole", "κ dB", "angen.", "P_FA fest", "gleit", "Gamma", "f.Q fest", "f.Q E", "Sym fest",
            "Sym gleit", "fest≠gl.", "begrenzt"))
        c16 = VORGABE[0] / 16.0
        for p in P:
            if p["teil"] != "A" or p["schluessel"] not in R:
                continue
            c = R[p["schluessel"]]
            kap = c["kappa"] / max(c["sym_gueltig"], 1)
            gam = (1 + c16 * kap / 176) ** -176
            zeile("   %-34s %9d %+8.3f %7.4f %s %s %9.2e %s %s %s %s %s %8.1e" % (
                p["zeile"]["fall"], c["sym"], 10 * math.log10(max(kap, 1e-9)), c["quote"] / c["sym"],
                fr(c["fa_f"], c["n_leer"], 9), fr(c["fa_g"], c["n_leer"], 9), gam, fr(c["q_f"], c["n_q"], 9),
                fr(c["q_e"], c["n_q"], 9), fr(c["sym_f"], c["sym_gueltig"], 9),
                fr(c["sym_g"], c["sym_gueltig"], 9), fr(c["diff"], c["n_ent"], 9), c["begrenzt"] / c["werte"]))
        c = get("A", "REF +10 dB ±30 Hz")
        if c:
            schluss["pfa"] = rate(c["fa_f"], c["n_leer"])
            schluss["fq_bf"] = rate(c["q_f"], c["n_q"])
            schluss["fq_e"] = rate(c["q_e"], c["n_q"])
            schluss["kappa"] = c["kappa"] / max(c["sym_gueltig"], 1)
    # ------------------------------------------------------------------------------------------------ B
    if any(k[0] == "B" for k in R):
        zeile("")
        zeile("B  Verpasster Ton, ein Sender mit T Tönen (Träger wie steuer.py Teil T), ±100 Hz, Versatz −2 … +2; fest / gleit")
        zeile("   Es/N0 " + " ".join("%19s" % ("T = %d" % T) for T in range(1, 6)))
        for es in B_ES:
            zeile("   %+5d " % es + " ".join(
                "%s/%s" % (fr(R[("B", T, es)]["v_f"], R[("B", T, es)]["n_ton"], 9), fr(R[("B", T, es)]["v_g"], R[("B", T, es)]["n_ton"], 9))
                if ("B", T, es) in R else "%19s" % "-" for T in range(1, 6)))
        sch = {}
        for T in range(1, 6):
            xs = [es for es in B_ES if ("B", T, es) in R]
            sf_ = schwelle(xs, [rate(R[("B", T, es)]["v_f"], R[("B", T, es)]["n_ton"]) for es in xs])
            sg_ = schwelle(xs, [rate(R[("B", T, es)]["v_g"], R[("B", T, es)]["n_ton"]) for es in xs])
            s10 = schwelle(xs, [rate(R[("B", T, es)]["v_f"], R[("B", T, es)]["n_ton"]) for es in xs], 0.1)
            sch[T] = (sf_, sg_, s10)
        zeile("   1-%%-Schwelle fest:  %s dB" % " / ".join(fz(sch[T][0]) for T in range(1, 6)))
        zeile("   1-%%-Schwelle gleit: %s dB" % " / ".join(fz(sch[T][1]) for T in range(1, 6)))
        zeile("   10-%%-Schwelle fest: %s dB" % " / ".join(fz(sch[T][2]) for T in range(1, 6)))
        zeile("   Gleitkomma-Modell steuer.txt:20-21 (M = 176 als Gamma-Zufall, Rauschen bekannt, c = 7,05): %s dB" %
              " / ".join("%+.2f" % ST_SCHWELLE[T] for T in range(1, 6)))
        spl = {}
        for T in range(1, 6):
            xs = [es for es in B_ES if ("B", T, es) in R and "v_p" in R[("B", T, es)]]
            spl[T] = schwelle(xs, [rate(R[("B", T, es)]["v_p"], R[("B", T, es)]["n_ton"]) for es in xs]) if xs else None
        if all(spl[T] is not None for T in range(1, 6)):
            zeile("   1-%%-Schwelle fest mit den Plan-Schwellen %d/%d/%d (c = 7,06 wie steuer.py, dieselben Symbole): %s dB" % (
                PLAN + (" / ".join(fz(spl[T]) for T in range(1, 6)),)))
            zeile("   Verschiebung durch die Vorgabe %d/%d/%d gegen den Plan: %s dB" % (VORGABE + (" / ".join(
                fz(None if sch[T][0] is None else sch[T][0] - spl[T], "%+.3f") for T in range(1, 6)),)))
        else:
            spl = {T: sch[T][0] for T in range(1, 6)}
        zeile("   fest (Plan-Schwellen) − steuer.txt: %s dB; fest − gleit (Vorgabe): %s dB" % (
            " / ".join(fz(None if spl[T] is None else spl[T] - ST_SCHWELLE[T], "%+.3f") for T in range(1, 6)),
            " / ".join(fz(None if None in sch[T][:2] else sch[T][0] - sch[T][1], "%+.3f") for T in range(1, 6))))
        schluss["b_plan"] = spl
        zeile("   je Ton (Es/N0 + 10·log10(44/T)): fest %s dB" % " / ".join(
            fz(None if sch[T][0] is None else sch[T][0] + 10 * math.log10(44.0 / T)) for T in range(1, 6)))
        schluss["b"] = sch
        fa = [R[k] for k in R if k[0] == "B"]
        zeile("   Fehlalarm der leeren Töne neben dem Sender (alle Punkte): fest %s, gleit %s" % (
            fr(sum(c["fa_f"] for c in fa), sum(c["n_leer"] for c in fa)).strip(),
            fr(sum(c["fa_g"] for c in fa), sum(c["n_leer"] for c in fa)).strip()))
        if all(spl[T] is not None for T in (1, 5)) and all(sch[T][0] is not None for T in (1, 5)):
            d1, d5 = spl[1] - ST_SCHWELLE[1], spl[5] - ST_SCHWELLE[5]
            dfg = max(abs(sch[T][0] - sch[T][1]) for T in range(1, 6) if None not in sch[T][:2])
            pruef.append(("Festkomma gegen steuer.txt (1 Ton −3,82 dB, 5 Töne +3,15 dB; gleiche Schwelle c = 7,06) und "
                          "gegen gleit ≤ 0,3 dB", abs(d1) <= 0.3 and abs(d5) <= 0.3 and dfg <= 0.3,
                          "1 Ton %+.2f dB (%+.3f), 5 Töne %+.2f dB (%+.3f), fest − gleit höchstens %.3f dB; mit der "
                          "Vorgabe %d/%d/%d: %+.2f / %+.2f dB" % ((spl[1], d1, spl[5], d5, dfg) + VORGABE +
                                                                  (sch[1][0], sch[5][0]))))
    # ------------------------------------------------------------------------------------------------ C
    if any(k[0] == "C" for k in R):
        zeile("")
        zeile("C  Frequenzablage (Versatz z): 1-%-Schwelle des verpassten Tons und Fehlalarm der leeren Töne (alle Es/N0)")
        zeile("   %8s %12s %12s %12s %12s %16s %16s" % ("Ablage", "T=1 fest", "T=1 gleit", "T=5 fest", "T=5 gleit",
                                                       "FA leer T=1", "FA leer T=5"))
        sc = {}
        for f in (0.0, 30.0, 100.0, 300.0):
            r = []
            fa = []
            for T in (1, 5):
                xs = [es for es in range(-8, 9, 2) if ("C", T, f, es) in R]
                for k in ("v_f", "v_g"):
                    r.append(schwelle(xs, [rate(R[("C", T, f, es)][k], R[("C", T, f, es)]["n_ton"]) for es in xs]))
                cs = [R[("C", T, f, es)] for es in xs]
                fa.append(fr(sum(c["fa_f"] for c in cs), sum(c["n_leer"] for c in cs), 16))
            sc[f] = r
            zeile("   %+6.0f Hz %s %s %s %s %s %s" % (f, fz(r[0]).rjust(12), fz(r[1]).rjust(12), fz(r[2]).rjust(12),
                                                    fz(r[3]).rjust(12), fa[0], fa[1]))
        schluss["c"] = sc
    # ------------------------------------------------------------------------------------------------ D
    if any(k[0] in ("D1", "D2", "D3") for k in R):
        zeile("")
        zeile("D  Lecken und falsche Quittung: 4 Ressourcen leer, starke SR-Töne 2 Plätze neben den Quittungsträgern")
        zeile("   (D1/D2) bzw. ein UL-Datensender neben T1 (D3); Raten je leerer Ressource (B/F: Ton 2q oder 2q + 1; E: Ton 2q)")
        zeile("   / je leerem SR-Platz / je leerem Ton im Abstand 1, 2, 3–4, ≥ 5 Plätze zum nächsten gesendeten Ton / je Symbol")
        zeile("   %-8s %6s %7s %4s %10s %10s %10s %10s %9s %9s %9s %9s %9s %9s" % (
            "Gruppe", "Es/N0", "Ablage", "Vers", "f.Q fest", "f.Q E", "f.Q gleit", "f.SR fest", "Abst 1", "Abst 2",
            "Abst 3-4", "Abst ≥5", "Sym", "verpasst"))
        for p in P:
            if p["teil"] != "D" or p["schluessel"] not in R:
                continue
            c, z = R[p["schluessel"]], p["zeile"]
            zeile("   %-8s %+6.0f %+7.0f %4s %s %s %s %s %s %s %s %s %s %s" % (
                z["gruppe"], z["es_s"], z["f"], z["v"], fr(c["q_f"], c["n_q"], 10), fr(c["q_e"], c["n_q"], 10),
                fr(c["q_g"], c["n_q"], 10), fr(c["sr_f"], c["n_sr"], 10), fr(c["fa_k0"], c["n_k0"], 9),
                fr(c["fa_k1"], c["n_k1"], 9), fr(c["fa_k2"], c["n_k2"], 9), fr(c["fa_k3"], c["n_k3"], 9),
                fr(c["sym_f"], c["sym_gueltig"], 9), fr(c["v_f"], c["n_ton"], 9)))
        for f in (0.0, 30.0, 100.0, 300.0):
            c = get("D1", 30.0, f)
            if c:
                schluss["fq%d" % f] = rate(c["q_f"], c["n_q"])
    # ------------------------------------------------------------------------------------------------ E
    if any(k[0] in ("E", "E-3") for k in R):
        zeile("")
        zeile("E  Mehrere Sender (Art B, ACK 90 %; ab Sender 4 SR auf freien Plätzen); Sender 0 = schwächster bei Es/N0 es0,")
        zeile("   die übrigen gleichverteilt bis Δmax darüber; Ablage gleichverteilt ±f; Versatz z")
        zeile("   %3s %5s %5s %5s %10s %10s %10s %10s %10s %10s %10s" % ("n", "es0", "Δmax", "f", "verp. alle", "verp. 0",
              "verp.0 gl", "f.Quitt.", "f.SR", "FA Abst 2", "Sym Fehler"))
        for p in P:
            if p["teil"] != "E" or p["schluessel"] not in R:
                continue
            c, z = R[p["schluessel"]], p["zeile"]
            zeile("   %3d %+5.0f %5.0f %5.0f %s %s %s %s %s %s %s" % (
                z["n_s"], z["es0"], z["dmax"], z["f"], fr(c["v_f"], c["n_ton"], 10), fr(c["v0_f"], c["n_ton0"], 10),
                fr(c["v0_g"], c["n_ton0"], 10), fr(c["q_f"], c["n_q"], 10), fr(c["sr_f"], c["n_sr"], 10),
                fr(c["fa_k1"], c["n_k1"], 10), fr(c["fehl_f"], c["sym_gueltig"], 10)))
        c = get("E", 4, 20.0, 100.0)
        if c:
            schluss["e"] = (rate(c["v0_f"], c["n_ton0"]), rate(c["q_f"], c["n_q"]))
    # ------------------------------------------------------------------------------------------------ F
    if any(k[0] in ("F1", "F2") for k in R):
        zeile("")
        zeile("F  Schwund der Strecke (je Sender eigene Phase), ±30 Hz, Versatz z")
        zeile("   F1 Schwelle des verpassten Tons (1 % / 10 %), fest | gleit:")
        sf1 = {}
        for T in (1, 5):
            for fd in (30.0, 90.0):
                xs = [es for es in range(-6, 21, 2) if ("F1", T, fd, es) in R]
                rf_ = [rate(R[("F1", T, fd, es)]["v_f"], R[("F1", T, fd, es)]["n_ton"]) for es in xs]
                rg_ = [rate(R[("F1", T, fd, es)]["v_g"], R[("F1", T, fd, es)]["n_ton"]) for es in xs]
                a = (schwelle(xs, rf_), schwelle(xs, rf_, 0.1), schwelle(xs, rg_), schwelle(xs, rg_, 0.1))
                sf1[(T, fd)] = a
                zeile("     T = %d, %2.0f Hz: %s / %s dB | %s / %s dB; Raten fest %s" % (
                    T, fd, fz(a[0]), fz(a[1]), fz(a[2]), fz(a[3]),
                    " ".join("%+d:%s" % (es, fr(R[("F1", T, fd, es)]["v_f"], R[("F1", T, fd, es)]["n_ton"], 0).strip())
                             for es in xs)))
        schluss["f"] = sf1
        for fd in (30.0, 90.0):
            c = get("F2", fd)
            if c:
                zeile("   F2 4 Sender, Δmax 10 dB, %2.0f Hz: verpasst alle %s, Sender 0 %s, falsche Quittung %s, falsche SR %s" % (
                    fd, fr(c["v_f"], c["n_ton"]).strip(), fr(c["v0_f"], c["n_ton0"]).strip(), fr(c["q_f"], c["n_q"]).strip(),
                    fr(c["sr_f"], c["n_sr"]).strip()))
    # ------------------------------------------------------------------------------------------------ L
    if any(k[0] == "L" for k in R):
        zeile("")
        zeile("L  Zwei Sender wie steuer.txt Teil T (ST:189-191): Träger 9 und 11 je +3 dB, Versatz −2 … +2, Ablage ±f.")
        zeile("   leer = Fehlalarm auf dem leeren Träger 10; mit = Vorgabe NG_TON (A ∧ N ∧ M), ohne = nur A (relative Schwellen")
        zeile("   aus, wie steuer.py); je Symbol ein Versuch")
        zeile("   %6s | %-41s | %-41s" % ("Es/N0", "±100 Hz: mit / ohne fest | mit / ohne gleit", "±30 Hz: mit / ohne fest | mit / ohne gleit"))
        lz = {}
        for es in range(-6, 41, 2):
            t = []
            for f in (100.0, 30.0):
                c = get("L", "leer", f, es)
                if c:
                    t.append("%s %s | %s %s" % (fr(c["z_f"], c["n_z"], 9), fr(c["z_a"], c["n_z"], 9),
                                                fr(c["z_g"], c["n_z"], 9), fr(c["z_ga"], c["n_z"], 9)))
                    for k in ("z_f", "z_a", "z_g", "z_ga"):
                        lz.setdefault((f, k), []).append((es, rate(c[k], c["n_z"])))
                else:
                    t.append("%41s" % "-")
            zeile("   %+6d | %s | %s" % (es, t[0], t[1]))
        zeile("   Fehlalarm steigt über 3e-3 / 1e-2 ab (Es/N0 in dB; „–“ = im Bereich bis +40 dB nie):")
        for f in (100.0, 30.0):
            zz = []
            for k, txt in (("z_f", "mit fest"), ("z_a", "ohne fest"), ("z_g", "mit gleit"), ("z_ga", "ohne gleit")):
                pts = lz.get((f, k), [])
                zz.append("%s %s / %s" % (txt, fz(anstieg([a for a, _ in pts], [b for _, b in pts], 3e-3), "%+.1f"),
                                          fz(anstieg([a for a, _ in pts], [b for _, b in pts], 1e-2), "%+.1f")))
            zeile("     ±%3.0f Hz: %s; steuer.txt:191 (ohne, gleit, Rauschen ideal): %+.1f / %+.1f" % (
                f, "; ".join(zz), ST_LEER[(f, 3e-3)], ST_LEER[(f, 1e-2)]))
        pts = [(es, r) for es, r in lz.get((100.0, "z_f"), []) if es <= 20]
        if pts:
            mx = max(pts, key=lambda a: a[1])
            schluss["l_max"] = mx
            pruef.append(("zwei Sender ±100 Hz, +3 dB: Fehlalarm je leerem Ton ≤ 3e-3 bis +20 dB mit den relativen Schwellen",
                          mx[1] <= 3e-3, "höchstens %.2e bei %+d dB (ohne relative Schwellen: %s)" % (
                              mx[1], mx[0], ", ".join("%+d: %.1e" % (es, r) for es, r in lz.get((100.0, "z_a"), [])
                                                     if es in (8, 12, 20)))))
        zeile("   nachbar = Träger 10 trägt einen Ton mit −3 dB zwischen den beiden +3-dB-Sendern: verpasst mit / ohne relative Schwellen (fest)")
        for f in (100.0, 30.0):
            xs = [es for es in range(-8, 9, 2) if ("L", "nachbar", f, es) in R]
            if xs:
                rm = [1 - rate(R[("L", "nachbar", f, es)]["z_f"], R[("L", "nachbar", f, es)]["n_z"]) for es in xs]
                ro = [1 - rate(R[("L", "nachbar", f, es)]["z_a"], R[("L", "nachbar", f, es)]["n_z"]) for es in xs]
                zeile("     ±%3.0f Hz: %s; 1-%%-Schwelle mit %s dB, ohne %s dB (steuer.txt:22: −0,88 dB)" % (
                    f, " ".join("%+d:%.1e/%.1e" % (es, a, b) for es, a, b in zip(xs, rm, ro)), fz(schwelle(xs, rm)),
                    fz(schwelle(xs, ro))))
    # ------------------------------------------------------------------------------------------------ R
    if any(k[0] == "R" for k in R):
        zeile("")
        zeile("R  Rauschbezug aus EINER Referenz (füllt den leeren Ring) gegen 8 gleitende; Tonsymbol: Ton 0 bei −4 dB, ±100 Hz,")
        zeile("   Versatz −2 … +2. κ = Bezug/wahres Rauschen (gleit), angen. = Anteil angenommener Referenzen")
        zeile("   %-34s %5s %8s %7s %10s %10s %10s %10s %10s" % ("Referenzen", "Zahl", "κ dB", "angen.", "P_FA fest",
                                                              "P_FA gleit", "f.Q fest", "verp. fest", "verp. gleit"))
        rr = {}
        for p in P:
            if p["teil"] != "R" or p["schluessel"] not in R:
                continue
            c, z = R[p["schluessel"]], p["zeile"]
            kap = c["kappa"] / max(c["sym_gueltig"], 1)
            rr[(z["fall"], z["modus"])] = (rate(c["fa_f"], c["n_leer"]), rate(c["v_f"], c["n_ton"]), kap)
            zeile("   %-34s %5s %+8.3f %7.4f %s %s %s %s %s" % (
                z["fall"], "1" if z["modus"] == "eins" else "8", 10 * math.log10(max(kap, 1e-9)), c["quote"] / c["sym"],
                fr(c["fa_f"], c["n_leer"], 10), fr(c["fa_g"], c["n_leer"], 10), fr(c["q_f"], c["n_q"], 10),
                fr(c["v_f"], c["n_ton"], 10), fr(c["v_g"], c["n_ton"], 10)))
        schluss["r"] = rr
    # ------------------------------------------------------------------------------------------------ S
    if any(k[0] in ("S", "S25") for k in R):
        zeile("")
        zeile("S  Strecke vom 2026-11-28: ein UE, Ablage je Paket gleichverteilt ±100 Hz, Zeitlage −9 … +2 Achtel, Pegel je")
        zeile("   Symbol ±8 dB um das mittlere Es/N0 (Tonsymbol und jede der 8 Referenzen unabhängig, Referenzen vom selben UE).")
        zeile("   verpasst je Ton (fest), n = Zahl der Töne der Maske; Masken %s" % (
            "; ".join("n = %d: %s" % (n, ",".join(str(t) for t in m)) for n, m in S_MASKEN.items())))
        zeile("   %6s %s %10s %10s %10s %10s %8s" % ("Es/N0", " ".join("%10s" % ("n = %d" % n) for n in S_MASKEN),
                                                      "FA je Ton", "f.Q B/F", "f.Q E", "f.SR", "κ dB"))
        ss = {}
        for es in S_ES:
            cs = [get("S", n, es) for n in S_MASKEN]
            if not any(cs):
                continue
            tot = {k: sum(c[k] for c in cs if c) for k in ("fa_f", "n_leer", "q_f", "q_e", "n_q", "sr_f", "n_sr", "kappa",
                                                          "sym_gueltig")}
            zeile("   %+6d %s %s %s %s %s %+8.2f" % (
                es, " ".join(fr(c["v_f"], c["n_ton"], 10) if c else "%10s" % "-" for c in cs),
                fr(tot["fa_f"], tot["n_leer"], 10), fr(tot["q_f"], tot["n_q"], 10), fr(tot["q_e"], tot["n_q"], 10),
                fr(tot["sr_f"], tot["n_sr"], 10), 10 * math.log10(max(tot["kappa"] / max(tot["sym_gueltig"], 1), 1e-9))))
        for n in S_MASKEN:
            xs = [es for es in S_ES if ("S", n, es) in R]
            rs = [rate(R[("S", n, es)]["v_f"], R[("S", n, es)]["n_ton"]) for es in xs]
            rg = [rate(R[("S", n, es)]["v_g"], R[("S", n, es)]["n_ton"]) for es in xs]
            ss[n] = (schwelle(xs, rs), schwelle(xs, rs, 0.1), schwelle(xs, rg), xs, rs)
        bsch = schluss.get("b", {})
        zeile("   1-%%-Schwelle fest (Mittel): %s dB; gleit: %s dB; 10 %%: %s dB" % (
            " / ".join(fz(ss[n][0]) for n in ss), " / ".join(fz(ss[n][2]) for n in ss), " / ".join(fz(ss[n][1]) for n in ss)))
        if bsch:
            zeile("   gegen den Rauschkanal (Teil B, 1 %%): %s dB mehr" % " / ".join(
                fz(None if (ss[n][0] is None or bsch.get(n, (None,))[0] is None) else ss[n][0] - bsch[n][0]) for n in ss))
        schluss["s"] = ss
        for n in (1, 5):
            t = []
            for es in (0, 10, 20, 34):
                c = get("S25", n, es)
                if c:
                    t.append("%+d dB: verp. %s FA %s f.Q %s κ %+.2f dB angen. %.3f" % (
                        es, fr(c["v_f"], c["n_ton"], 0).strip(), fr(c["fa_f"], c["n_leer"], 0).strip(),
                        fr(c["q_f"], c["n_q"], 0).strip(),
                        10 * math.log10(max(c["kappa"] / max(c["sym_gueltig"], 1), 1e-9)), c["quote"] / c["sym"]))
            if t:
                zeile("   S25 (25 %% der Referenzen ohne Signal), n = %d: %s" % (n, "; ".join(t)))
    # ------------------------------------------------------------------------------------------------ M
    pa = [p for p in P if p["teil"] == "A" and p["schluessel"] in R and "qa_10" in R[p["schluessel"]]]
    pd = [p for p in P if p["teil"] == "D" and p["schluessel"] in R and ("qp_%d" % PROBE_RAND[0]) in R[p["schluessel"]]]
    if pa or pd or any(("qp_%d" % PROBE_RAND[0]) in R.get(("S", n, es), {}) for n in S_MASKEN for es in S_ES):
        zeile("")
        zeile("M  Pegelprobe (Vorschlag für die MAC, C2.7; ändert nichts an ton_fest/ng_ton_det): ein erkannter Ton gilt nur,")
        zeile("   wenn sein Pegelbyte (Paket Typ 8, Byte 6 + t, 0,5 dB über dem Rauschen je Platz) ≥ 2·(P_erw − Rand) ist;")
        zeile("   P_erw = mittleres Es/N0 des UE an der BS (aus seinen Datenschlitzen) + 10·log10(44/n), n = Zahl der Töne,")
        zeile("   die das UE in diesem Symbol höchstens sendet (Art B/F: 1, Art E: Quittungen + SR, bis 5). Raten fest.")
        for p in pa:
            c = R[p["schluessel"]]
            zeile("   A %-32s f.Q B/F ohne Probe %s; Pegel ≥ %s" % (
                p["zeile"]["fall"], fr(c["q_f"], c["n_q"], 0).strip(),
                ", ".join("%d dB: %s" % (a, fr(c["qa_%d" % a], c["n_q"], 0).strip()) for a in PROBE_ABS)))
        if pd:
            zeile("   T1 neben dem Datensender (D3, P_erw = Es/N0 des Datensenders + 16,4 dB, Art F): f.Q B/F je leerer Ressource")
            zeile("   %-12s %6s %8s %10s %s" % ("Gruppe", "Es/N0", "Versatz", "ohne", " ".join("%10s" % ("Rand %d" % r) for r in PROBE_RAND)))
            for p in pd:
                c, z = R[p["schluessel"]], p["zeile"]
                zeile("   %-12s %+6.0f %8s %s %s" % (z["gruppe"], z["es_s"], z["v"], fr(c["q_f"], c["n_q"], 10),
                                                 " ".join(fr(c["qp_%d" % r], c["n_q"], 10) for r in PROBE_RAND)))
        if all(("S", n, es) in R for n in S_MASKEN for es in S_ES):
            zeile("   Strecke (Teil S): 1-%-Schwelle des verpassten Tons (mittleres Es/N0) und falsche Quittung über alle Es/N0")
            for r in (None,) + PROBE_RAND:
                kv = "v_f" if r is None else "vqp_%d" % r
                kq = "q_f" if r is None else "qp_%d" % r
                sw = []
                for n in S_MASKEN:
                    xs = list(S_ES)
                    sw.append(fz(schwelle(xs, [rate(R[("S", n, es)][kv], R[("S", n, es)]["n_ton"]) for es in xs])))
                tq = sum(R[("S", n, es)][kq] for n in S_MASKEN for es in S_ES)
                nq = sum(R[("S", n, es)]["n_q"] for n in S_MASKEN for es in S_ES)
                hq = [(es, sum(R[("S", n, es)][kq] for n in S_MASKEN), sum(R[("S", n, es)]["n_q"] for n in S_MASKEN))
                      for es in S_ES if es >= 20]
                zeile("     %-10s 1 %%: %s dB; f.Q B/F alle %s, ab +20 dB %s" % (
                    "ohne" if r is None else "Rand %d dB" % r, " / ".join(sw), fr(tq, nq, 0).strip(),
                    fr(sum(a for _, a, _ in hq), sum(b for _, _, b in hq), 0).strip()))
    # ------------------------------------------------------------------------------------------------ G
    zeile("")
    zeile("G  Festkomma gegen Gleitkomma (dieselben s16-Werte): verschiedene Entscheidungen je Ton und Teil")
    for t in ("A", "B", "C", "D", "E", "F", "H", "L", "R", "S"):
        cs = [R[p["schluessel"]] for p in P if p["teil"] == t and p["schluessel"] in R]
        if cs:
            d, n = sum(c["diff"] for c in cs), sum(c["n_ent"] for c in cs)
            zeile("   Teil %s: %d von %d (%s)" % (t, d, n, fr(d, n).strip()))
    if "b" in schluss:
        df = [schluss["b"][T][0] - schluss["b"][T][1] for T in range(1, 6) if None not in schluss["b"][T][:2]]
        zeile("   1-%%-Schwelle fest − gleit (Teil B, T = 1 … 5): %s dB" % " / ".join("%+.3f" % x for x in df))
        schluss["dfg"] = max(np.abs(df)) if df else None
    # ------------------------------------------------------------------------------------------------ H
    gk = {}
    for name, schl in (("R", ("A", "REF +10 dB ±30 Hz")), ("V", ("B", 1, -4)), ("L100", ("D1", 30.0, 100.0)),
                       ("L300", ("D1", 30.0, 300.0)), ("W", ("E", 4, 20.0, 100.0)), ("N", ("H1",)), ("NB", ("H2",)),
                       ("L20", ("D1", 20.0, 100.0)), ("W30", ("E", 4, 30.0, 100.0))):
        if schl in R and "gitter" in R[schl]:
            gk[name] = (R[schl]["gitter"], R[schl])
    zl = [(es, R[("L", "leer", 100.0, es)]) for es in L_GITTER_ES
          if ("L", "leer", 100.0, es) in R and "gitter" in R[("L", "leer", 100.0, es)]]
    t1 = [R[s] for s in (("D3", 0), ("D3s", 34.0)) if s in R and "gitter" in R[s]]
    if len(gk) == 9 and all(len(next(iter(g.values()))) == len(GT_FELDER) for g, _ in gk.values()) and \
            all(k in gk["R"][0] for k in [(cc, xn, xm) for cc in GITTER_C for xn in GITTER_N for xm in GITTER_M]):
        def ob(k, n):
            """obere Grenze (≈ 2σ, Poisson) einer Rate k/n"""
            return (k + 2.0 * math.sqrt(k + 1.0)) / n if n else float("nan")
        zeile("")
        zeile("H  Schwellen (Gitter auf denselben Symbolen): P_FA Rauschen (A) | verpasst T = 1, −4 dB (B) | verpasst Sender 0")
        zeile("   (E n = 4, Δmax 20, ±100 Hz) | verpasst SR-Ton 0 dB neben SR-Ton +%g dB (H2, ±100 Hz) | falsche Quittung D1 30 dB" % H2_DELTA)
        zeile("   ±100 / ±300 Hz | falsche SR neben starkem SR (H1) | Fehlalarm leerer Ton zwischen zwei Sendern (L, ±100 Hz, höchster")
        zeile("   Wert über %s dB) | nur zur Kenntnis: verpasst Sender 0 bei Δmax 30 dB (E), falsche Quittung D1 20 dB ±100 Hz" %
              "/".join("%+d" % e for e in L_GITTER_ES))
        zeile("   und in T1 neben einem Datensender")
        zeile("   (D3 30 dB Versatz 0 / D3 Strecke 34 dB ±8 dB). REGEL (C2.2): (1) Grenzen mit der oberen 2σ-Grenze der Zählung")
        zeile("   (k + 2·√(k + 1))/n: P_FA ≤ 1,25e-3, f.Q 100 ≤ 1e-4, f.SR H1 ≤ 1e-3, L ≤ 3e-3 (Plan §5.2); (2) unter den erfüllenden")
        zeile("   das größte XN (die Nachbarschwelle trifft nur SR-Töne mit belegtem Nachbarplatz, Kosten: Spalte verp. H2);")
        zeile("   (3) die kleinste Summe verp. B + verp. E0; (4) bei Gleichstand (2σ) die wenigsten Abweichungen vom Plan")
        zeile("   (113/42/60), dann der kleinere P_FA. „ok*“ = Grenzen nur ohne Zählreserve erfüllt.")
        zeile("   %4s %4s %4s %10s %10s %10s %10s %10s %10s %10s %10s %10s %10s %10s %10s  %s" % (
            "C16", "XN", "XM", "P_FA", "verp. B", "verp. E0", "verp. H2", "f.Q 100", "f.Q 300", "f.SR H1", "L max", "E0 Δ30",
            "f.Q D1 20", "T1 D3", "T1 Str.", "Regel"))
        tab = []
        gR, cR = gk["R"]
        gV, cV = gk["V"]
        gW, cW = gk["W"]
        g1, c1 = gk["L100"]
        g3, c3 = gk["L300"]
        gN, _ = gk["N"]
        gB, cB = gk["NB"]
        g2, c2 = gk["L20"]
        g30, c30 = gk["W30"]
        for cc in GITTER_C:
            for xn in GITTER_N:
                for xm in GITTER_M:
                    k = (cc, xn, xm)
                    pfa = rate(gR[k][0], cR["n_leer"])
                    vb = rate(gV[k][1], cV["n_ton"])
                    ve = rate(gW[k][2], cW["n_ton0"])
                    vn = rate(gB[k][2], cB["n_ton0"])
                    q1 = rate(g1[k][3], c1["n_q"])
                    q3 = rate(g3[k][3], c3["n_q"])
                    nh = rate(gN[k][4], gN[k][5])
                    lz = [(c["gitter"][k][6], c["gitter"][k][7]) for _, c in zl]
                    lm = max([rate(a, b) for a, b in lz] or [float("nan")])
                    q2 = rate(g2[k][3], c2["n_q"])
                    v30 = rate(g30[k][2], c30["n_ton0"])
                    ok = pfa <= 1.25e-3 and q1 <= 1e-4 and nh <= 1e-3 and lm <= 3e-3
                    rob = (ob(gR[k][0], cR["n_leer"]) <= 1.25e-3 and ob(g1[k][3], c1["n_q"]) <= 1e-4 and
                           ob(gN[k][4], gN[k][5]) <= 1e-3 and all(ob(a, b) <= 3e-3 for a, b in lz))
                    sig = 2 * math.sqrt(max(vb, 1e-12) / max(cV["n_ton"], 1) + max(ve, 1e-12) / max(cW["n_ton0"], 1))
                    tq = [rate(c["gitter"][k][3], c["n_q"]) for c in t1] + [float("nan")] * (2 - len(t1))
                    tab.append(dict(k=k, pfa=pfa, vb=vb, ve=ve, vn=vn, q1=q1, q3=q3, nh=nh, lm=lm, ok=ok, rob=rob, sig=sig, tq=tq,
                                    q2=q2, v30=v30))
        kand = [r for r in tab if r["rob"]]
        if kand:
            xn_g = max(r["k"][1] for r in kand)
            kand = [r for r in kand if r["k"][1] == xn_g]
            bmin = min(r["vb"] + r["ve"] for r in kand)
            sig = min(r["sig"] for r in kand if r["vb"] + r["ve"] <= bmin + 1e-15)
            gleich = [r for r in kand if r["vb"] + r["ve"] <= bmin + sig]
            wahl = min(gleich, key=lambda r: (sum(1 for a, b in zip(r["k"], PLAN) if a != b), r["pfa"]))["k"]
        else:
            wahl = min(tab, key=lambda r: (r["q1"], r["vb"] + r["ve"]))["k"]
        for r in tab:
            k = r["k"]
            zeile("   %4d %4d %4d %10.2e %10.2e %10.2e %10.2e %10.2e %10.2e %10.2e %10.2e %10.2e %10.2e %10.2e %10.2e  %s%s%s%s" % (
                k[0], k[1], k[2], r["pfa"], r["vb"], r["ve"], r["vn"], r["q1"], r["q3"], r["nh"], r["lm"], r["v30"], r["q2"],
                r["tq"][0], r["tq"][1], "erfüllt" if r["rob"] else ("ok*" if r["ok"] else "-"), "  ← Empfehlung" if k == wahl else "",
                "  (Plan)" if k == PLAN else "", "  (Vorgabe ton_fest)" if (k == VORGABE and VORGABE != PLAN) else ""))
        schluss["wahl"] = wahl
        schluss["wahl_ok"] = bool(kand)
        schluss["gitter_tab"] = {r["k"]: r for r in tab}
    # ------------------------------------------------------------------------------------------------ Tafeln MAC
    if "b" in schluss or "s" in schluss:
        zeile("")
        zeile("T  Tafeln für die MAC (mac_sim/phy_ersatz.c, C2.7/C2.13): verpasst je Ton nach Zahl n der Töne im Symbol, gemessen")
        zeile("   mit NG_TON = Vorgabe; Index [n − 1][Es/N0-Schritt]. Rauschkanal = Teil B (±100 Hz, Versatz −2 … +2, Es/N0 je")
        zeile("   Datenzelle des UE, −10 … +8 dB in 1-dB-Schritten, darüber 0); Strecke = Teil S (mittleres Es/N0 −6 … +36 dB in")
        zeile("   2-dB-Schritten). 0.0 = kein Treffer in 20 000·n Tönen. Zwischenwerte log-linear.")
        if all(("B", T, es) in R for T in range(1, 6) for es in B_ES):
            zeile("   static const double TON_VERP_RAUSCH[5][%d] = {   /* Es/N0 %+d … %+d dB, 1 dB */" % (len(B_ES), B_ES[0], B_ES[-1]))
            for T in range(1, 6):
                zeile("       %s%s   /* n = %d */" % (_c_feld([rate(R[("B", T, es)]["v_f"], R[("B", T, es)]["n_ton"]) for es in B_ES]),
                                                    "," if T < 5 else "", T))
            zeile("   };")
        if all(("S", n, es) in R for n in S_MASKEN for es in S_ES):
            zeile("   static const double TON_VERP_STRECKE[5][%d] = {   /* mittleres Es/N0 %+d … %+d dB, 2 dB */" % (
                len(S_ES), S_ES[0], S_ES[-1]))
            for n in S_MASKEN:
                zeile("       %s%s   /* n = %d */" % (_c_feld([rate(R[("S", n, es)]["v_f"], R[("S", n, es)]["n_ton"]) for es in S_ES]),
                                                    "," if n < 5 else "", n))
            zeile("   };")
        if "pfa" in schluss:
            zeile("   #define TON_FA_TON   %.2e   /* je leerem Ton, nur Rauschen (A, REF +10 dB ±30 Hz) */" % schluss["pfa"])
            zeile("   #define TON_FQ_E     %.2e   /* falsche Quittung je leerer Ressource, Art E (Ton 2q) */" % schluss["fq_e"])
            zeile("   #define TON_FQ_BF    %.2e   /* falsche Quittung je leerer Ressource, Art B/F (Ton 2q oder 2q + 1) */" %
                  schluss["fq_bf"])
    # ------------------------------------------------------------------------------------------------ Vorschläge, Grenzen
    if all(x in R for x in (("A", "Rauschen, ohne Regel (Plan)"), ("D3", 0), ("D3s", 34.0), ("D1", 20.0, 100.0),
                            ("D1", 30.0, 300.0), ("D2", -3), ("D2", 2), ("R", "REF +40 dB ±100 Hz", "acht"),
                            ("R", "REF +10 dB ±30 Hz", "eins"), ("R", "REF +10 dB ±30 Hz", "acht"), ("E", 4, 30.0, 100.0),
                            ("E", 8, 30.0, 100.0))) and "b" in schluss and "s" in schluss:
        kk = {t: int(K[tf.TON_TRAEGER[t]]) for t in range(tf.NT)}
        ack = [kk[t] for t in range(8)]
        dq = {t: min(abs(kk[t] - a) for a in ack) for t in tf.SR_FREI}
        # Suche: größte untereinander nicht benachbarte Menge mit Abstand ≥ 3 zu allen Quittungsträgern, ergänzt um möglichst
        # viele nicht benachbarte Plätze mit Abstand 2; Gleichstand: größere Summe der Abstände
        import itertools
        d3 = [t for t in tf.SR_FREI if dq[t] >= 3]
        frei = lambda m: all(abs(kk[x] - kk[y]) > 1 for x, y in itertools.combinations(m, 2))   # noqa: E731
        best = None
        for r in range(len(d3), 0, -1):
            for m in itertools.combinations(d3, r):
                if not frei(m):
                    continue
                e = []
                for t in sorted((t for t in tf.SR_FREI if dq[t] == 2), key=lambda t: kk[t]):
                    if frei(list(m) + e + [t]):
                        e.append(t)
                wert = (len(m), len(e), sum(dq[t] for t in m))
                if best is None or wert > best[0]:
                    best = (wert, sorted(m, key=lambda t: kk[t]), e)
            if best is not None:
                break
        sa, sb = best[1], best[2]
        sc = [t for t in sorted(tf.SR_FREI, key=lambda t: kk[t]) if t not in sa + sb]
        g = lambda *k: R[tuple(k)]                                                    # noqa: E731
        zeile("")
        zeile("V  Vorschläge an die MAC (C2.7) und Bedingungen, unter denen die Töne nicht tragen (Zahlen dieser Datei)")
        zeile("   V1 Pegelprobe (Teil M) mit Rand 12 dB: ein Quittungston des UE u gilt nur mit Pegelbyte ≥ 2·(SNR_UL(u) +")
        zeile("      10·log10(44/n_max) − 12); n_max = 1 bei Art B/F, bei Art E Zahl der zugeteilten Ressourcen + 1. Kostet auf der")
        zeile("      Strecke keine Verfehlung (Teil M), nimmt die falschen Quittungen in T1 neben dem eigenen Datensender (D3")
        zeile("      Strecke 34 dB: %s → < 1e-6) und im Rauschen bei SNR_UL ≥ 7,6 dB (B/F) bzw. ≥ 14,6 dB (E) weg (A: Pegel ≥ 12 dB" %
              fr(g("D3s", 34.0)["q_f"], g("D3s", 34.0)["n_q"], 0).strip())
        zeile("      %s statt %s)." % (fr(g("A", "REF +10 dB ±30 Hz")["qa_12"], g("A", "REF +10 dB ±30 Hz")["n_q"], 0).strip(),
                                       fr(g("A", "REF +10 dB ±30 Hz")["q_f"], g("A", "REF +10 dB ±30 Hz")["n_q"], 0).strip()))
        zeile("   V2 SR-Töne in dieser Reihenfolge vergeben: zuerst %s (≥ 3 FFT-Plätze von jedem Quittungsträger, untereinander" %
              ", ".join(str(t) for t in sa))
        zeile("      nicht benachbart), dann %s (2 Plätze von einem Quittungsträger, zu keinem vergebenen benachbart), erst" %
              ", ".join(str(t) for t in sb))
        zeile("      danach %s (mit belegtem Nachbarplatz: Teil L/H2). Bis %d SR-Nutzer gibt es so kein Lecken über einen Platz"
              % (", ".join(str(t) for t in sc), len(sa + sb)))
        zeile("      und bis %d keines über zwei Plätze in eine Quittungsressource (D1 20 dB ±100 Hz: f.Q %s)." % (
            len(sa), fr(g("D1", 20.0, 100.0)["q_f"], g("D1", 20.0, 100.0)["n_q"], 0).strip()))
        zeile("   Die Töne tragen nicht (Raten fest, Vorgabe %d/%d/%d):" % VORGABE)
        zeile("   – unter der 1-%%-Schwelle: Rauschkanal %s dB (1 Ton) … %s dB (5 Töne) Es/N0 je Datenzelle; Strecke heute (±8 dB)" % (
            fz(schluss["b"][1][0]), fz(schluss["b"][5][0])))
        zeile("     %s … %s dB im Mittel" % (fz(schluss["s"][1][0]), fz(schluss["s"][5][0])))
        zeile("   – Ablage ±300 Hz neben starken Sendern: falsche Quittung %s (30 dB, D1); UL-Ablage muss ≤ ±100 Hz bleiben" %
              fr(g("D1", 30.0, 300.0)["q_f"], g("D1", 30.0, 300.0)["n_q"], 0).strip())
        zeile("   – Zeitversatz außerhalb −2 … +1 Abtastwerte (−16 … +8 Achtel) neben starken Sendern: −3: %s, +2: %s (D2, 30 dB)" % (
            fr(g("D2", -3)["q_f"], g("D2", -3)["n_q"], 0).strip(), fr(g("D2", 2)["q_f"], g("D2", 2)["n_q"], 0).strip()))
        zeile("   – T1 neben einem starken UL-Datensender ohne Pegelprobe: 30 dB %s, Strecke 34 dB ±8 dB %s (D3)" % (
            fr(g("D3", 0)["q_f"], g("D3", 0)["n_q"], 0).strip(), fr(g("D3s", 34.0)["q_f"], g("D3s", 34.0)["n_q"], 0).strip()))
        zeile("   – Pegelunterschied ≥ 30 dB zwischen UE im selben Tonsymbol: schwächster Sender verpasst %s (4 Sender) / %s (8)" % (
            fr(g("E", 4, 30.0, 100.0)["v0_f"], g("E", 4, 30.0, 100.0)["n_ton0"], 0).strip(),
            fr(g("E", 8, 30.0, 100.0)["v0_f"], g("E", 8, 30.0, 100.0)["n_ton0"], 0).strip()))
        c4, c8 = g("R", "REF +40 dB ±100 Hz", "acht"), g("R", "REF +10 dB ±30 Hz", "acht")
        zeile("   – Rauschbezug nur aus sehr starken Referenzen (+40 dB, ±100 Hz): κ %+.2f dB, Ton bei −4 dB verpasst %s statt %s" % (
            10 * math.log10(c4["kappa"] / max(c4["sym_gueltig"], 1)), fr(c4["v_f"], c4["n_ton"], 0).strip(),
            fr(c8["v_f"], c8["n_ton"], 0).strip()))
        c1, cr = g("R", "REF +10 dB ±30 Hz", "eins"), g("A", "Rauschen, ohne Regel (Plan)")
        zeile("   – Rauschbezug aus nur einer Referenz: P_FA %s statt %s; aus Referenzen ohne Signal ohne Ringregel: P_FA %s" % (
            fr(c1["fa_f"], c1["n_leer"], 0).strip(), fr(c8["fa_f"], c8["n_leer"], 0).strip(),
            fr(cr["fa_f"], cr["n_leer"], 0).strip()))
    # ------------------------------------------------------------------------------------------------ Prüfpunkte, Schluss
    if pruef:
        zeile("")
        zeile("P  Prüfpunkte (Plan §5.2, C2.2)")
        for name, ok, txt in pruef:
            zeile("   %-6s %s: %s" % ("PASS" if ok else "FAIL", name, txt))
    zeile("")
    teile = []
    if "pfa" in schluss:
        teile.append("P_FA Rauschen %.2e je Ton (κ %+.2f dB), falsche Quittung je leerer Ressource E %.1e / B,F %.1e" % (
            schluss["pfa"], 10 * math.log10(schluss["kappa"]), schluss["fq_e"], schluss["fq_bf"]))
    if "b" in schluss:
        teile.append("verpasst 1 %% bei %s (1 Ton) / %s dB (5 Töne) fest" % (fz(schluss["b"][1][0]), fz(schluss["b"][5][0])))
    if "dfg" in schluss and schluss["dfg"] is not None:
        teile.append("fest−gleit ≤ %.3f dB" % schluss["dfg"])
    for f in (100, 300):
        if "fq%d" % f in schluss:
            teile.append("falsche Quittung 30 dB/±%d Hz %.1e" % (f, schluss["fq%d" % f]))
    if "e" in schluss:
        teile.append("4 Sender Δ20 dB: Sender 0 verpasst %.1e, falsche Quittung %.1e" % schluss["e"])
    if "l_max" in schluss:
        teile.append("zwei Sender ±100 Hz bis +20 dB: FA höchstens %.1e" % schluss["l_max"][1])
    if "s" in schluss and 1 in schluss["s"]:
        teile.append("Strecke heute 1 %% bei %s (1 Ton) / %s dB (5 Töne)" % (fz(schluss["s"][1][0]), fz(schluss["s"][5][0])))
    if "f" in schluss and (1, 90.0) in schluss["f"]:
        teile.append("Schwund 90 Hz 1 Ton 1 %% bei %s dB" % fz(schluss["f"][(1, 90.0)][0]))
    if "wahl" in schluss:
        teile.append("Empfehlung NG_TON C16 %d XN %d XM %d (%s)" % (schluss["wahl"] + (
            "alle Grenzen erfüllt" if schluss["wahl_ok"] else "KEINE Kombination erfüllt alle Grenzen",)))
    if pruef:
        teile.append("Prüfpunkte %d/%d PASS" % (sum(1 for _, ok, _ in pruef if ok), len(pruef)))
    zeile("SCHLUSS TON_C2: " + "; ".join(teile))
    os.makedirs(os.path.dirname(os.path.abspath(aus)), exist_ok=True)
    with open(aus, "w") as f:
        f.write("\n".join(w) + "\n")
    # TSV je Messpunkt
    tsv.append("\t".join(("teil", "schluessel", "symbole", "es", "verpasst", "n_ton", "fa_je_ton", "n_leer", "fq_bf", "fq_e",
                          "n_q", "f_sr", "kappa_db", "angenommen", "ziel_erkannt_mit", "ziel_erkannt_ohne", "n_ziel",
                          "fest_ungleich_gleit", "s")))
    for p in P:
        c = R.get(p["schluessel"])
        if not c:
            continue
        kap = c["kappa"] / max(c["sym_gueltig"], 1)
        tsv.append("\t".join(str(x) for x in (
            p["teil"], repr(p["schluessel"]), c["sym"], p["es"], "%.4e" % rate(c["v_f"], c["n_ton"]), c["n_ton"],
            "%.4e" % rate(c["fa_f"], c["n_leer"]), c["n_leer"], "%.4e" % rate(c["q_f"], c["n_q"]),
            "%.4e" % rate(c["q_e"], c["n_q"]), c["n_q"], "%.4e" % rate(c["sr_f"], c["n_sr"]),
            "%+.3f" % (10 * math.log10(max(kap, 1e-9))), "%.4f" % (c["quote"] / c["sym"]),
            "%.4e" % rate(c.get("z_f", 0), c.get("n_z", 0)), "%.4e" % rate(c.get("z_a", 0), c.get("n_z", 0)), c.get("n_z", 0),
            c["diff"], "%.1f" % c.get("zeit", 0.0))))
    with open(os.path.splitext(aus)[0] + ".tsv", "w") as f:
        f.write("\n".join(tsv) + "\n")
    return w


# ---------------------------------------------------------------------------------------------------- Prüfvektoren
def vektor_zusatz():
    """Zusatzfälle von C2.2 zum Vektorsatz (C2-Naht §4.5 Nr. 3): je Zeile der Regel §2.3 eine Maske (aufgerufen wie in
    der Naht beschrieben, mit Sender-Vektoren tx_*), eine und acht Referenzen (auch mit Signal), zwei UE, die Strecke
    vom 2026-11-28 (Bruchteil-Zeitlage, ±100 Hz, ±8 dB) und starke Referenzen. Gleicher Aufbau wie
    ton_fest.pruefvektoren/fall (dieselben Felder), fester Startwert."""
    faelle = []
    rng = np.random.default_rng(20261128 + 202)
    wr = tf.welle_ref(rng, 8)
    c16v, xnv, xmv = VORGABE

    def ref_mess(spez, es_db, g):
        """eine UL-Referenz: spez dict(pegel_db, cfo_hz, achtel, signal) → (PU, e_ref, PG)"""
        if spez.get("signal", True):
            w = wr if spez.get("achtel") is None else _verzoegere(wr, spez["achtel"] / 8.0)
            rt = [dict(w=w, idx=rng.integers(0, 8, 1), pegel_db=spez.get("pegel_db", 10.0 - es_db),
                       cfo_hz=spez.get("cfo_hz", 30.0 * (1.0 if rng.random() < 0.5 else -1.0)))]
        else:
            rt = []
        rr, ri, _ = tf.kanal(rt, es_db, rng, 1, g)
        PU, e, PG = tf.bezug_ref(rr, ri, tf.B_SYM, mit_pg=True)
        return int(PU[0]), int(e[0]), int(PG[0])

    def fall(name, sender, es_db, refs=8, ref_spez=None, c16=c16v, xn=xnv, xm=xmv, tx=None):
        teile = []
        for s in sender:
            w = tf.welle_ton(s["maske"])
            if s.get("achtel"):
                w = _verzoegere(w, s["achtel"] / 8.0)
            teile.append(dict(w=w, pegel_db=s.get("pegel_db", 0.0), cfo_hz=s.get("cfo_hz", 0.0),
                              versatz=s.get("versatz", 0)))
        spz = ref_spez if ref_spez is not None else [dict() for _ in range(refs)]
        pk = [s.get("pegel_db", 0.0) for s in sender] + [r.get("pegel_db", 10.0 - es_db) for r in spz
                                                          if r.get("signal", True)]
        g = float(tf.agc(pk or [0.0], es_db))
        sr_, si_, _ = tf.kanal(teile, es_db, rng, 1, g)
        folge = [ref_mess(r, es_db, g) for r in spz]
        bez = tf.Rauschbezug(1)
        zaehlt = [bool(bez.neu(np.array([a]), np.array([b]), np.array([c]))[0]) for a, b, c in folge]
        Zr = tf.empfange_ton(sr_, si_, tf.ENDE, bez, c16, xn, xm)
        d = dict(name=name, strom_i=sr_[0], strom_q=si_[0], ende=tf.ENDE, bezug=folge, zaehlt=zaehlt,
                 ring_m=bez.m[0].copy(), ring_F=bez.F[0].copy(), n_ref=int(bez.n[0]), c16=c16, xn=xn, xm=xm)
        for k, v in Zr.items():
            d[k] = v[0] if np.ndim(v) >= 1 else v
        if tx is not None:
            ws = tf.sende_ton(np.asarray(tx)[None])
            d["tx"] = dict(maske=np.asarray(tx, dtype=bool), **{k: v[0] for k, v in ws.items()})
        faelle.append(d)

    qm = tf.quittungsmaske
    # Regel C2-Naht §2.3, je Zeile (sr im Aufruf = „SR nimmt an diesem Symbol teil“ nach der Spalte „sendet SR“)
    m = qm("E", [1, 1, 1, 1], [1, 0, 1, 1], sr=True, sr_ton=22)                         # §11 Nr. 4: Töne 0, 4, 6, 22
    fall("t2_E_naht11_4 (Töne 0,4,6,22)", [dict(maske=m, cfo_hz=40.0)], 6.0, tx=m)
    m = qm("E", [0, 0, 0, 1], [0, 0, 0, 1], sr=False)                                  # nur D3 von DL K−1 richtig
    fall("t2_E_nur_d3 (Ton 6)", [dict(maske=m, cfo_hz=-25.0, versatz=-1)], 0.0, tx=m)
    m = qm("B", [1, 1, 1, 0], [1, 1, 1, 0], sr=True, sr_ton=22)                         # §11 Nr. 5: Ton 1
    fall("t2_B_alle_ok_sr (Ton 1)", [dict(maske=m, cfo_hz=10.0)], -2.0, tx=m)
    m = qm("B", [1, 1, 1, 0], [1, 0, 1, 0], sr=True, sr_ton=22)                         # D1 falsch → Ton 22
    fall("t2_B_d1_falsch_sr (Ton 22)", [dict(maske=m, cfo_hz=-60.0)], 3.0, tx=m)
    m = qm("B", [1, 1, 1, 0], [1, 0, 1, 0], sr=False)                                  # kein Ton, PTT angefordert
    fall("t2_B_d1_falsch_ohne_sr (leer)", [dict(maske=m)], 10.0, tx=m)
    m = qm("F", [0, 1], [0, 1], t1=True)                                                # §11 Nr. 6: Ton 2
    fall("t1_F_d1 (Ton 2)", [dict(maske=m, cfo_hz=70.0)], -3.0, tx=m)
    m = qm("F", [1, 1], [1, 1], sr=True, sr_ton=25, t1=True)                            # Ton 1
    fall("t1_F_alle_ok_sr (Ton 1)", [dict(maske=m)], 12.0, tx=m)
    m = qm("F", [1, 1], [1, 0], sr=True, sr_ton=25, t1=True)                            # Ton 25
    fall("t1_F_teil_sr (Ton 25)", [dict(maske=m, cfo_hz=-30.0)], 1.0, tx=m)
    m = qm("E", [], [], sr=True, sr_ton=40, t1=True)                                    # T1, E/B/aus mit sr_t1: Ton 40
    fall("t1_EB_sr_t1 (Ton 40)", [dict(maske=m, cfo_hz=30.0, versatz=1)], -1.0, tx=m)
    m = qm("E", [], [], sr=False)                                                       # T2 F/aus, T1 ohne SR: nichts
    fall("t2_aus (kein Sender)", [], 0.0, tx=m)
    # Rauschbezug aus einer und aus acht Referenzen, Referenz ohne Signal
    m = np.zeros(tf.NT, dtype=bool)
    m[3] = True
    fall("eine_referenz_mit_signal (+10 dB, füllt den Ring)", [dict(maske=m)], -2.0, refs=1, tx=m)
    fall("acht_referenzen_strecke (±8 dB, ±100 Hz, Zeitlage)", [dict(maske=m)], -2.0,
         ref_spez=[dict(pegel_db=float(rng.uniform(-8, 8)) + 6.0, cfo_hz=float(rng.uniform(-100, 100)),
                        achtel=int(rng.integers(-9, 3))) for _ in range(8)])
    fall("referenzen_mit_luecken (3 von 9 ohne Signal)", [dict(maske=m)], 4.0,
         ref_spez=[dict(signal=(j % 3 != 1)) for j in range(9)])
    fall("starke_referenzen_40dB_100Hz", [dict(maske=m)], 4.0,
         ref_spez=[dict(pegel_db=36.0, cfo_hz=100.0 * (1 if j % 2 else -1)) for j in range(8)])
    # zwei UE: Art E (Töne 0, 4) und Art B (Ton 7 = ACK + SR von D3) mit Pegelunterschied und Ablage
    m1 = qm("E", [1, 0, 1, 0], [1, 0, 1, 0])
    m2 = qm("B", [0, 0, 0, 1], [0, 0, 0, 1], sr=True, sr_ton=30)
    fall("zwei_ue_E_und_B (+3 dB, ±100 Hz)", [dict(maske=m1, cfo_hz=-100.0, versatz=-1),
                                              dict(maske=m2, pegel_db=3.0, cfo_hz=100.0)], 2.0, tx=m1)
    # Strecke vom 2026-11-28: Bruchteil-Zeitlage, Ablage, Pegel
    m = S_MASKEN[4]
    mk = np.zeros(tf.NT, dtype=bool)
    mk[list(m)] = True
    fall("strecke_heute (Töne 0,4,6,22, −9/8, +81 Hz, +7 dB)", [dict(maske=mk, pegel_db=7.0, cfo_hz=81.0, achtel=-9)], 6.0,
         ref_spez=[dict(pegel_db=float(rng.uniform(-8, 8)), cfo_hz=float(rng.uniform(-100, 100)),
                        achtel=int(rng.integers(-9, 3))) for _ in range(8)], tx=mk)
    fall("strecke_heute_schwach (Ton 2, +2/8, −97 Hz, −8 dB)", [dict(maske=_maske(S_MASKEN[1]), pegel_db=-8.0,
                                                                    cfo_hz=-97.0, achtel=2)], 0.0,
         ref_spez=[dict(pegel_db=float(rng.uniform(-8, 8)), cfo_hz=float(rng.uniform(-100, 100)),
                        achtel=int(rng.integers(-9, 3))) for _ in range(8)])
    return faelle


def _maske(toene):
    m = np.zeros(tf.NT, dtype=bool)
    m[list(toene)] = True
    return m


def vektoren(ordner, zahl):
    faelle = tf.pruefvektoren(1, zahl) + vektor_zusatz()
    n = tf.schreibe_vektoren(ordner, faelle)
    # Gegenprobe: zweimal erzeugt gleich (fester Startwert), jede Maske der Zusatzfälle wie verlangt
    f2 = vektor_zusatz()
    gleich = all((a["paket"] == b["paket"]).all() and (a["strom_i"] == b["strom_i"]).all()
                 for a, b in zip(faelle[-len(f2):], f2))
    return n, gleich, faelle


# ---------------------------------------------------------------------------------------------------- Hauptprogramm
# ==================================================================================================== C3.25
# Teile N, J, K, U (Kopf „C3.25“): eigener Punktsatz, eigener Speicher, eigene Ausgabe ergebnis/ton_c3.txt. Die Teile
# A … S des Stands C2 (oben) bleiben, wie sie sind.
C3_TEILE = "NJKU"
AUS_C3 = os.path.join(HIER, "ergebnis", "ton_c3.txt")
SPEICHER_C3 = os.path.join(HIER, "ergebnis", "ton_c3_punkte.json")
SPUR_LP3 = os.path.normpath(os.path.join(HIER, "..", "funk", "c2_2026-11-29", "spur_ohne_ue_bs.txt"))
EVM = tf.EVM_LP3_DB
M4 = (0, 2, 4, 6)                                 # vier Quittungstöne (Art E, alle richtig) wie LP3 (a)
LDB = 10.0 * math.log10(2.0) / 256.0              # 1/256 log2 in dB
J_VOR = 41.0                                      # wahres Es/N0 des starken Senders: gemessen 33,0 dB + 8 dB Bezug (LP3 a)
_C3W = {}


def buckel_aus_spur(pfad=SPUR_LP3):
    """Rauschfaktor m je |k| aus einer Mitschrift „TON BS …“ OHNE Sender (hnap_ng --ton-spur; LP3 spur_ohne_ue_bs.txt).
    Rechenweg: der Rauschbezug steht in der ganzen Mitschrift fest (ein RB-Wert), die Schwelle T also auch; dann ist die
    Meldewahrscheinlichkeit eines Platzes mit der Rauschleistung m·N genau p = exp(−T/(m·N)). Bezug p0 = Meldungen auf
    den 32 Plätzen |k| ≥ 7 je Platz und Tonsymbol (m = 1), also m_k = ln p0 / ln p_k mit p_k = Meldungen auf k = ±|k|
    je Platz und Tonsymbol. Die Zuordnung Ton → Träger der Mitschrift ist die Tafel 3 (Stand C2).
    → dict(n, rb, p0, c_eff, je={|k|: (Meldungen −k, +k, p, m)})"""
    import re
    zahl = {}
    n, rb = 0, set()
    k3 = [int(k) for k in tf.TAFEL3.ton_k]
    for z in open(pfad, errors="replace"):
        m = re.search(r"TON BS (\d+) (T\d) verloren (\d+) RB (\d+) maske 0x([0-9a-f]+)", z)
        if not m or m.group(3) != "0":
            continue
        n += 1
        rb.add(int(m.group(4)))
        mk = int(m.group(5), 16)
        for t in range(tf.NT):
            if (mk >> t) & 1:
                zahl[k3[t]] = zahl.get(k3[t], 0) + 1
    aussen = sum(v for k, v in zahl.items() if abs(k) >= 7)
    p0 = aussen / float(32 * n) if n else float("nan")
    je = {}
    for a in range(1, 7):
        zm, zp = zahl.get(-a, 0), zahl.get(a, 0)
        p = (zm + zp) / float(2 * n) if n else float("nan")
        je[a] = (zm, zp, p, math.log(p0) / math.log(p) if 0 < p < 1 and 0 < p0 < 1 else float("nan"))
    return dict(n=n, rb=sorted(rb), aussen=aussen, p0=p0, c_eff=-math.log(p0) if 0 < p0 < 1 else float("nan"), je=je)


def buckel_text(pfad=SPUR_LP3):
    b = buckel_aus_spur(pfad)
    z = ["Rauschbuckel aus %s" % pfad,
         "  %d Tonsymbole ohne Sender, Rauschbezug RB %s; |k| ≥ 7: %d Meldungen auf 32 Plätzen → p0 = %.3e je Platz und "
         "Tonsymbol (Schwelle T/N = −ln p0 = %.2f)" % (b["n"], b["rb"], b["aussen"], b["p0"], b["c_eff"])]
    for a, (zm, zp, p, m) in sorted(b["je"].items()):
        z.append("  |k| = %d: %3d Meldungen (k = −%d: %d, +%d: %d), p = %.3e, m = ln p0 / ln p = %.2f (%+.2f dB); im Modell "
                 "ton_fest.BUCKEL_LP3[%d] = %.2f" % (a, zm + zp, a, zm, a, zp, p, m, 10 * math.log10(m), a,
                                                    tf.BUCKEL_LP3[a]))
    gleich = all(abs(b["je"][a][3] - tf.BUCKEL_LP3[a]) < 0.006 for a in range(1, 7))
    z.append("  BUCKEL %s: ton_fest.BUCKEL_LP3 %s der Rechnung (auf 0,01)" % ("PASS" if gleich else "FAIL",
                                                                              "gleich" if gleich else "UNGLEICH"))
    return z, gleich


def punkte_c3(faktor):
    P = []

    def neu(teil, schl, n, **kw):
        P.append(dict(teil=teil, schluessel=(teil,) + tuple(schl), n=max(200, int(round(n * faktor))), **kw))
    # ---- N: nur Rauschen im Tonsymbol; Fehlalarm und Lage der Schwelle je Art der Referenzen, Regel 1 und 2
    for name, misch in (("REF +10 dB", [(1.0, 10.0, None)]), ("REF +20 dB", [(1.0, 20.0, None)]),
                        ("REF +6 dB", [(1.0, 6.0, None)]), ("REF +3 dB", [(1.0, 3.0, None)]),
                        ("REF 0 dB", [(1.0, 0.0, None)]), ("REF −3 dB", [(1.0, -3.0, None)]),
                        ("REF −6 dB", [(1.0, -6.0, None)]), ("nur Rauschen", [(1.0, None, None)]),
                        ("25 % Rauschen, 75 % +10 dB", [(0.25, None, None), (0.75, 10.0, None)]),
                        ("75 % Rauschen, 25 % +10 dB", [(0.75, None, None), (0.25, 10.0, None)]),
                        ("stark 41 dB mit Eigenrauschen", [(1.0, J_VOR, EVM)])):
        neu("N", ("gleit", name), 200000, es=0.0, misch=misch, reserve=45.0,
            vor=(misch[0][1:] if misch[0][2] is not None else (10.0, None)))      # Vorlauf: 8 Referenzen +10 dB bzw. stark
    neu("N", ("eins", "EINE Referenz +10 dB"), 200000, es=0.0, eins=10.0, reserve=45.0)
    neu("N", ("eins", "EINE Referenz ohne Signal"), 200000, es=0.0, eins=None, reserve=45.0)
    # ---- J: Pegelsprung (8 Referenzen mit dem Pegel davor, k mit dem Pegel danach), vier Töne mit dem Pegel danach
    for schritt, ks in ((36.4, (0, 1, 2, 3, 4, 8, 16)), (20.0, (1, 8)), (30.0, (1, 8)), (40.0, (1, 8))):
        for k in ks:
            neu("J", ("ab", schritt, k), 20000, vor=J_VOR, nach=J_VOR - schritt, k=k)
    for k in (1, 8):
        neu("J", ("auf", 36.4, k), 20000, vor=J_VOR - 36.4, nach=J_VOR, k=k)
    # ---- K: schwacher (stark − 30 dB) neben starkem Sender: Anteil starker Referenzen, Töne des schwachen
    for stark in (33.0, 35.0, 41.0):
        for anteil in (0.0, 0.5, 0.875, 0.97):
            for toene in ((0,), M4):
                neu("K", (stark, anteil, len(toene)), 40000, stark=stark, anteil=anteil, toene=toene)
    # ---- U: Tafel 4 mit dem Rauschbuckel von LP3
    for name, snr in (("nur Rauschen", None), ("REF +10 dB", 10.0)):
        neu("U", ("fa", name), 400000, es=0.0, snr=snr)
    for tafel in (3, 4):
        for ton in range(8):
            for es in (-4.0, -3.0, -2.0):
                neu("U", ("verp", tafel, ton, es), 20000, tafel=tafel, ton=ton, es=es)
    for es_d in (30.0, 34.0, 40.0):
        neu("U", ("t1", es_d), 100000, es_d=es_d)
    for pegel in (10.0, 20.0, 30.0):
        neu("U", ("paar", pegel), 100000, pegel=pegel)
    return P


def _c3_welle(toene, tafel):
    k = (tuple(toene), tafel)
    if k not in _C3W:
        m = np.zeros(tf.NT, dtype=bool)
        m[list(toene)] = True
        _C3W[k] = tf.welle_ton(m, tafel=tafel)
    return _C3W[k]


def _c3_ref(rng, R, es, g, snr, evm=None, cfo=30.0, buckel=None):
    """R UL-Referenzen bei der Verstärkung g: snr = Es/N0 der Referenz (None: nur Rauschen), evm = Eigenrauschen des
    Senders, buckel = Rauschfaktoren des Empfängers → (PU, e_ref, PG) je (R,)"""
    wr = _wr()[0]
    teile = []
    if snr is not None:
        tl = dict(w=wr, idx=rng.integers(0, wr.shape[0], R), pegel_db=snr - es, cfo_hz=cfo * rng.choice([-1.0, 1.0], R))
        if evm is not None:
            tl["evm_db"] = evm
        teile = [tl]
    rr, ri, _ = tf.kanal(teile, es, rng, R, g)
    if buckel:
        dr, di = tf.rausch_buckel(rng, R, es, g, buckel)
        rr, ri = np.clip(rr + dr, -32768, 32767), np.clip(ri + di, -32768, 32767)
    return tf.bezug_ref(rr, ri, tf.B_SYM, mit_pg=True)


def _c3_misch(rng, R, es, g, misch, buckel=None):
    """R Referenzen, je Referenz zufällig eine Art aus misch = [(Anteil, snr, evm)] → (PU, e_ref, PG, Art je Referenz)"""
    wahl = rng.choice(len(misch), R, p=[a for a, _, _ in misch])
    PU, E, PG = (np.zeros(R, dtype=np.int64) for _ in range(3))
    for j, (_, snr, evm) in enumerate(misch):
        sel = np.nonzero(wahl == j)[0]
        if len(sel):
            PU[sel], E[sel], PG[sel] = _c3_ref(rng, len(sel), es, g, snr, evm, buckel=buckel)
    return PU, E, PG, wahl


def _c3_gleit(PU, E, PG, B):
    """gleitende Ringe für B Tonsymbole aus B + 15 Referenzen (die ersten 8 sind der Vorlauf): Symbol j sieht den Ring
    nach Referenz j + 15 → (Rauschbezug Regel 1, Rauschbezug Regel 2, aufgenommen 1, aufgenommen 2)"""
    M, FF, N, AN, _ = tf.ring_folge(PU, E, PG)
    r2 = tf.ring_folge2(PU, E, PG)
    sl = slice(len(PU) - B, len(PU))
    return (tf.Rauschbezug.aus_ring(M[sl], FF[sl], N[sl]),
            tf.Rauschbezug.aus_ring(r2["m"][sl], r2["F"][sl], r2["n"][sl], r2["os"][sl], regel=2),
            int(AN[sl].sum()), int(r2["an"][sl].sum()))


def _c3_ideal(es, g):
    """λ(NS) + 256·F_max eines idealen Rings: 8 Referenzen mit je 22 Rauschzellen der Leistung 64·σ²·g²"""
    s2 = 10 ** (-es / 10.0) * tf.NFFT / float(tf.NT) * g * g
    return 256.0 * math.log2(tf.N_REF * 22 * tf.NFFT * s2 / 16.0)


def _c3_lage(bz, ideal):
    NS, Fm, _ = bz.summe()
    v = (tf.lam(NS) + bz.korrektur() + 256 * Fm - ideal) * LDB
    return float(v.sum()), float((v * v).sum())


def _c3_energie(s_r, s_i):
    yr, yi, e_t = tf.lade_ton(s_r, s_i, tf.ENDE)
    Xr, Xi = tf.sf.v_fft64(yr, yi)
    return tf.traeger_energie(Xr, Xi)[2], e_t


def _c3_erk(E, e_t, bz, tafel=4):
    NS, Fm, gl = bz.summe()
    return tf.erkenne(E, e_t, NS, Fm, gl, VORGABE[0], VORGABE[1], VORGABE[2], tafel, bz.korrektur())


def _c3_zaehl(c, E, e_t, b1, b2, ideal, gesendet, tafel=4):
    """gemeinsame Zählung der Teile N, J, K: verpasst und Fehlalarm je Regel, Lage der Schwelle"""
    B = E.shape[0]
    leer = np.ones(tf.NT, dtype=bool)
    leer[list(gesendet)] = False
    for nr, bz in ((1, b1), (2, b2)):
        mk = _c3_erk(E, e_t, bz, tafel)["maske"]
        c["verp%d" % nr] = int((~mk[:, list(gesendet)]).sum()) if gesendet else 0
        c["fa%d" % nr] = int(mk[:, leer].sum())
        c["fas%d" % nr] = int(mk[:, leer].any(1).sum())
        s, q = _c3_lage(bz, ideal)
        c["lage%d" % nr], c["lageq%d" % nr] = s, q
    c.update(sym=B, n_ges=B * len(gesendet), n_leer=B * int(leer.sum()))
    return c


def stapel_c3(p, rng, B):
    teil, schl = p["teil"], p["schluessel"]
    c = {}
    if teil == "N":
        es = p["es"]
        g = float(tf.agc([p["reserve"]], es))
        ideal = _c3_ideal(es, g)
        if schl[1] == "gleit":
            vor = _c3_ref(rng, tf.N_REF, es, g, p["vor"][0], p["vor"][1])
            PU, E_, PG, _ = _c3_misch(rng, B + tf.N_REF - 1, es, g, p["misch"])
            b1, b2, a1, a2 = _c3_gleit(np.concatenate([vor[0], PU]), np.concatenate([vor[1], E_]),
                                       np.concatenate([vor[2], PG]), B)
        else:
            PU, E_, PG = _c3_ref(rng, B, es, g, p["eins"])
            b1, b2 = tf.Rauschbezug(B), tf.Rauschbezug(B, regel=2)
            a1, a2 = int(b1.neu(PU, E_, PG).sum()), int(b2.neu(PU, E_, PG).sum())
        s_r, s_i, _ = tf.kanal([], es, rng, B, g)
        E, e_t = _c3_energie(s_r, s_i)
        _c3_zaehl(c, E, e_t, b1, b2, ideal, ())
        c.update(an1=a1, an2=a2, n_ref=B)
    elif teil == "J":
        es = min(p["vor"], p["nach"])                       # Pegel 0 dB = der schwächere der beiden Pegel
        g = float(tf.agc([abs(p["vor"] - p["nach"])], es))
        ideal = _c3_ideal(es, g)
        b1, b2 = tf.Rauschbezug(B), tf.Rauschbezug(B, regel=2)
        a1 = a2 = 0
        for j in range(tf.N_REF + p["k"]):
            snr = p["vor"] if j < tf.N_REF else p["nach"]
            PU, E_, PG = _c3_ref(rng, B, es, g, snr, EVM)
            x1, x2 = b1.neu(PU, E_, PG), b2.neu(PU, E_, PG)
            if j >= tf.N_REF:
                a1 += int(x1.sum())
                a2 += int(x2.sum())
        s_r, s_i, _ = tf.kanal([dict(w=_c3_welle(M4, 4), pegel_db=p["nach"] - es, cfo_hz=30.0 * rng.choice([-1.0, 1.0], B),
                                     versatz=rng.choice(Z, B), evm_db=EVM)], es, rng, B, g)
        E, e_t = _c3_energie(s_r, s_i)
        _c3_zaehl(c, E, e_t, b1, b2, ideal, M4)
        c.update(an1=a1, an2=a2, n_ref=B * p["k"])
    elif teil == "K":
        es = p["stark"] - 30.0                              # Pegel 0 dB = der schwache Sender
        g = float(tf.agc([30.0], es))
        ideal = _c3_ideal(es, g)
        misch = [(p["anteil"], p["stark"], EVM), (1.0 - p["anteil"], es, EVM)] if p["anteil"] > 0 else [(1.0, es, EVM)]
        vor = _c3_ref(rng, tf.N_REF, es, g, es, EVM)
        PU, E_, PG, _ = _c3_misch(rng, B + tf.N_REF - 1, es, g, misch)
        b1, b2, a1, a2 = _c3_gleit(np.concatenate([vor[0], PU]), np.concatenate([vor[1], E_]),
                                   np.concatenate([vor[2], PG]), B)
        s_r, s_i, _ = tf.kanal([dict(w=_c3_welle(p["toene"], 4), cfo_hz=30.0 * rng.choice([-1.0, 1.0], B),
                                     versatz=rng.choice(Z, B), evm_db=EVM)], es, rng, B, g)
        E, e_t = _c3_energie(s_r, s_i)
        _c3_zaehl(c, E, e_t, b1, b2, ideal, p["toene"])
        c.update(an1=a1, an2=a2, n_ref=B)
    elif schl[1] == "fa":
        es = p["es"]
        g = float(tf.agc([13.0], es))
        ideal = _c3_ideal(es, g)
        vor = _c3_ref(rng, tf.N_REF, es, g, 10.0, buckel=tf.BUCKEL_LP3)
        PU, E_, PG = _c3_ref(rng, B + tf.N_REF - 1, es, g, p["snr"], buckel=tf.BUCKEL_LP3)
        b1, b2, _, _ = _c3_gleit(np.concatenate([vor[0], PU]), np.concatenate([vor[1], E_]), np.concatenate([vor[2], PG]), B)
        s_r, s_i, _ = tf.kanal([], es, rng, B, g)
        dr, di = tf.rausch_buckel(rng, B, es, g)
        E, e_t = _c3_energie(np.clip(s_r + dr, -32768, 32767), np.clip(s_i + di, -32768, 32767))
        for nr, bz in ((1, b1), (2, b2)):
            c["fa_i%d" % nr] = [int(v) for v in _c3_erk(E, e_t, bz)["erkannt"].sum(0)]      # je Träger i
            s, q = _c3_lage(bz, ideal)
            c["lage%d" % nr], c["lageq%d" % nr] = s, q
        c["sym"] = B
    elif schl[1] == "verp":
        es = p["es"]
        g = float(tf.agc([0.0, 10.0], es))
        vor = _c3_ref(rng, tf.N_REF, es, g, es + 10.0, buckel=tf.BUCKEL_LP3)
        PU, E_, PG = _c3_ref(rng, B + tf.N_REF - 1, es, g, es + 10.0, buckel=tf.BUCKEL_LP3)
        _, b2, _, _ = _c3_gleit(np.concatenate([vor[0], PU]), np.concatenate([vor[1], E_]), np.concatenate([vor[2], PG]), B)
        s_r, s_i, _ = tf.kanal([dict(w=_c3_welle((p["ton"],), p["tafel"]), cfo_hz=100.0 * rng.choice([-1.0, 1.0], B),
                                     versatz=rng.integers(-2, 3, B))], es, rng, B, g)
        dr, di = tf.rausch_buckel(rng, B, es, g)
        E, e_t = _c3_energie(np.clip(s_r + dr, -32768, 32767), np.clip(s_i + di, -32768, 32767))
        mk = _c3_erk(E, e_t, b2, p["tafel"])["maske"]
        c.update(sym=B, verp=int((~mk[:, p["ton"]]).sum()))
    elif schl[1] == "t1":
        es = 0.0
        g = float(tf.agc([p["es_d"]], es))
        wd = _wr()[1]
        vor = _c3_ref(rng, tf.N_REF, es, g, 10.0)
        PU, E_, PG = _c3_ref(rng, B + tf.N_REF - 1, es, g, 10.0)
        _, b2, _, _ = _c3_gleit(np.concatenate([vor[0], PU]), np.concatenate([vor[1], E_]), np.concatenate([vor[2], PG]), B)
        s_r, s_i, _ = tf.kanal([dict(w=wd, idx=rng.integers(0, wd.shape[0], B), pegel_db=p["es_d"],
                                     cfo_hz=100.0 * rng.choice([-1.0, 1.0], B))], es, rng, B, g)
        E, e_t = _c3_energie(s_r, s_i)
        erk = _c3_erk(E, e_t, b2)["erkannt"]
        c.update(sym=B, fa_i=[int(v) for v in erk.sum(0)])
        for tafel in (3, 4):                                # falsche Quittung in T1: Töne 0 … 3 (q = 0, 1)
            tr = tf.tontafel(tafel).ton_traeger
            c["fq%d" % tafel] = int(erk[:, tr[:4]].any(1).sum())
            c["fqe%d" % tafel] = int(erk[:, tr[[0, 2]]].any(1).sum())
    else:                                                   # "paar": Ton 2 (k = +8) gesendet, Ton 3 (k = +7) leer
        es = 0.0
        g = float(tf.agc([p["pegel"], 10.0], es))
        vor = _c3_ref(rng, tf.N_REF, es, g, 10.0)
        PU, E_, PG = _c3_ref(rng, B + tf.N_REF - 1, es, g, 10.0)
        _, b2, _, _ = _c3_gleit(np.concatenate([vor[0], PU]), np.concatenate([vor[1], E_]), np.concatenate([vor[2], PG]), B)
        s_r, s_i, _ = tf.kanal([dict(w=_c3_welle((2,), 4), pegel_db=p["pegel"], cfo_hz=100.0 * rng.choice([-1.0, 1.0], B),
                                     versatz=rng.integers(-2, 2, B))], es, rng, B, g)
        E, e_t = _c3_energie(s_r, s_i)
        mk = _c3_erk(E, e_t, b2)["maske"]
        c.update(sym=B, verp=int((~mk[:, 2]).sum()), paar=int(mk[:, 3].sum()), fa=int(mk[:, 4:].sum()),
                 fq=int(mk[:, [0, 1, 4, 5, 6, 7]].any(1).sum()))
    return c


def _addiere_c3(a, b):
    for k, v in b.items():
        if isinstance(v, list):
            a[k] = [x + y for x, y in zip(a.get(k, [0] * len(v)), v)]
        else:
            a[k] = a.get(k, 0) + v
    return a


def lauf_punkt_c3(arg):
    p, lauf = arg
    rng = np.random.default_rng([SEED + 1, zlib.crc32(repr(p["schluessel"]).encode()), lauf])
    t0 = time.time()
    c, n = {}, 0
    while n < p["n"]:
        B = min(STAPEL, p["n"] - n)
        _addiere_c3(c, stapel_c3(p, rng, B))
        n += B
    c["zeit"] = time.time() - t0
    return p["schluessel"], c


def _o2(k, n):
    """obere 2σ-Grenze der Zählung (wie Regel H des Stands C2)"""
    return (k + 2.0 * math.sqrt(k + 1.0)) / n if n else float("nan")


def bericht_c3(P, R, kopf, aus):
    w = [kopf, ""]
    pruef = []

    def get(*schl):
        return R.get(tuple(schl))

    def merke(name, ok, text):
        pruef.append((name, ok, text))
    z, gleich = (buckel_text() if os.path.isfile(SPUR_LP3) else (["Mitschrift %s fehlt" % SPUR_LP3], False))
    w += ["Modell des Empfängers und des starken Senders (aus LP3 = ng/funk/c2_2026-11-29/ergebnis.txt)",
          "  Eigenrauschen des Senders EVM = %.1f dB je Datenzelle: bei UL-SNR 33,0 dB (TX −10 dB) liegt der Rauschbezug "
          "32,8 dB, bei schwachem Sender 24,6 … 25,0 dB (LP3 a), also κ = +8 dB = 6,3; wahres Es/N0 = 33,0 + 8,0 = 41 dB; "
          "EVM = (κ − 1)/10^4,1 = 4,2e-4" % EVM] + ["  " + t for t in z] + [""]
    merke("Rauschbuckel: BUCKEL_LP3 = Rechnung aus der Mitschrift ohne UE", gleich, z[-1].strip())
    # ---------------------------------------------------------------------------------------------- N
    w += ["N  Nur Rauschen im Tonsymbol: Fehlalarm je Ton und Lage der Schwelle gegen den idealen Ring, Regel 1 (E-T4, "
          "Stand C2) und Regel 2 (E-T11 … E-T13) auf denselben Referenzen und Symbolen; NG_TON %d/%d/%d"
          % VORGABE,
          "   %-34s %9s %9s %9s %8s %8s %8s %8s" % ("Referenzen", "P_FA R1", "P_FA R2", "o. 2σ R2", "Lage R1", "Lage R2",
                                                    "aufg. R1", "aufg. R2")]
    n_ok, n_all, schlimm = True, 0, 0.0
    for p in P:
        if p["teil"] != "N":
            continue
        c = get(*p["schluessel"])
        if c is None:
            continue
        n_all += 1
        o2 = _o2(c["fa2"], c["n_leer"])
        schlimm = max(schlimm, o2)
        n_ok &= o2 <= 1.25e-3
        w.append("   %-34s %s %s %9.2e %+8.2f %+8.2f %8.3f %8.3f" % (
            p["schluessel"][2], fr(c["fa1"], c["n_leer"], 9), fr(c["fa2"], c["n_leer"], 9), o2, c["lage1"] / c["sym"],
            c["lage2"] / c["sym"], c["an1"] / max(c["n_ref"], 1), c["an2"] / max(c["n_ref"], 1)))
    w += ["   Lage in dB; „aufg.“ = Anteil aufgenommener Referenzen. Vergleich: ton_c2.txt Teil A (Regel 1, REF +10 dB): "
          "P_FA 4,76e-4; ohne Annahmeregel mit Referenzen ohne Signal 1,29e-3 (ton_c2.txt Teil V g).", ""]
    if n_all:
        merke("N: P_FA je Ton mit Regel 2 ≤ 1e-3 (obere 2σ-Grenze ≤ 1,25e-3) bei jeder Art von Referenzen", n_ok,
              "größte obere Grenze %.2e über %d Punkte" % (schlimm, n_all))
        a, b = get("N", "gleit", "REF +10 dB"), get("N", "gleit", "nur Rauschen")
        if a and b:
            merke("N: Referenzen ohne Signal verschieben die Schwelle der Regel 2 um höchstens ±0,3 dB (Regel 1 ohne "
                  "Annahme: −0,74 dB)", abs(b["lage2"] / b["sym"] - a["lage2"] / a["sym"]) <= 0.3,
                  "%+.2f dB gegen %+.2f dB mit REF +10 dB" % (b["lage2"] / b["sym"], a["lage2"] / a["sym"]))
            merke("N: Regel 2 = Regel 1 bei REF +10 dB (Lage auf 0,1 dB)",
                  abs(a["lage2"] / a["sym"] - a["lage1"] / a["sym"]) <= 0.1,
                  "Lage %+.2f / %+.2f dB, P_FA %.2e / %.2e" % (a["lage1"] / a["sym"], a["lage2"] / a["sym"],
                                                               rate(a["fa1"], a["n_leer"]), rate(a["fa2"], a["n_leer"])))
    # ---------------------------------------------------------------------------------------------- J
    w += ["J  Pegelsprung (LP3 Befund 2): 8 Referenzen mit dem Pegel davor, k mit dem Pegel danach (beide mit "
          "Eigenrauschen), dann vier Töne (0, 2, 4, 6; Tafel 4) mit dem Pegel danach, ±30 Hz, Versatz z",
          "   %-26s %3s %9s %9s %9s %9s %8s %8s %8s" % ("Sprung", "k", "verp. R1", "verp. R2", "FA R1", "FA R2", "Lage R1",
                                                        "Lage R2", "aufg. R1")]
    j1 = j16 = None
    for p in P:
        if p["teil"] != "J":
            continue
        c = get(*p["schluessel"])
        if c is None:
            continue
        w.append("   %-26s %3d %s %s %s %s %+8.2f %+8.2f %8.3f" % (
            "%s %.1f dB (%.1f → %.1f dB)" % ("−" if p["schluessel"][1] == "ab" else "+", p["schluessel"][2], p["vor"],
                                             p["nach"]), p["k"], fr(c["verp1"], c["n_ges"], 9), fr(c["verp2"], c["n_ges"], 9),
            fr(c["fa1"], c["n_leer"], 9), fr(c["fa2"], c["n_leer"], 9), c["lage1"] / c["sym"], c["lage2"] / c["sym"],
            c["an1"] / max(c["n_ref"], 1)))
        if p["schluessel"][1:3] == ("ab", 36.4):
            j1 = c if p["k"] == 1 else j1
            j16 = c if p["k"] == 16 else j16
    w += ["   LP3 (a), gemessen: nach dem Sprung −10 → −46 dB erkennt der Stand C2 113 von 1549 Tönen bei 4,6 dB (verpasst "
          "0,93); in Stufen abgesenkt verpasst er dort 1 von 5974 (ergebnis.txt:23, 87).", ""]
    if j1 and j16:
        merke("J: nach −36 dB und EINER schwachen Referenz erkennt Regel 2 die vier Töne (verpasst ≤ 2 % bei 4,6 dB); "
              "Regel 1 bleibt hängen (verpasst > 50 %, wie LP3)", rate(j1["verp2"], j1["n_ges"]) <= 0.02
              and rate(j1["verp1"], j1["n_ges"]) > 0.5,
              "verpasst R2 %.2e, R1 %.2e; nach 16 Referenzen R2 %.2e, R1 %.2e" % (
                  rate(j1["verp2"], j1["n_ges"]), rate(j1["verp1"], j1["n_ges"]), rate(j16["verp2"], j16["n_ges"]),
                  rate(j16["verp1"], j16["n_ges"])))
        merke("J: der Ring der Regel 2 hängt nach 16 Referenzen nicht mehr am alten Pegel (Lage ±0,5 dB)",
              abs(j16["lage2"] / j16["sym"]) <= 0.5, "Lage R2 %+.2f dB, R1 %+.2f dB" % (j16["lage2"] / j16["sym"],
                                                                                       j16["lage1"] / j16["sym"]))
    # ---------------------------------------------------------------------------------------------- K
    w += ["K  Schwacher neben starkem Sender (30 dB): Referenzen des starken (Eigenrauschen %.1f dB) und des schwachen "
          "zufällig gemischt; im Tonsymbol sendet nur der schwache (Tafel 4), ±30 Hz, Versatz z" % EVM,
          "   %-18s %7s %5s %9s %9s %9s %9s %8s %8s %9s" % ("stark / schwach", "Anteil", "Töne", "verp. R1", "verp. R2",
                                                            "FA R1", "FA R2", "Lage R1", "Lage R2", "Anheb. R2")]
    k_ok, k_n, k_max = True, 0, 0.0
    for p in P:
        if p["teil"] != "K":
            continue
        c = get(*p["schluessel"])
        c0 = get("K", p["stark"], 0.0, len(p["toene"]))
        if c is None:
            continue
        anh = (c["lage2"] / c["sym"] - c0["lage2"] / c0["sym"]) if c0 else float("nan")
        if c0 and p["anteil"] > 0 and p["anteil"] < 0.95:
            k_n += 1
            k_max = max(k_max, anh)
            k_ok &= anh <= 1.0
        w.append("   %-18s %7.3f %5d %s %s %s %s %+8.2f %+8.2f %+9.2f" % (
            "%.0f / %.0f dB" % (p["stark"], p["stark"] - 30.0), p["anteil"], len(p["toene"]),
            fr(c["verp1"], c["n_ges"], 9), fr(c["verp2"], c["n_ges"], 9), fr(c["fa1"], c["n_leer"], 9),
            fr(c["fa2"], c["n_leer"], 9), c["lage1"] / c["sym"], c["lage2"] / c["sym"], anh))
    w += ["   „Anheb. R2“ = Lage der Regel 2 gegen die Zeile mit Anteil 0 (nur der schwache Sender). Anteil 0,97: zwischen "
          "zwei Referenzen des schwachen liegen im Mittel 32 starke; nach %d starken in Folge beginnt der Ring mit einer "
          "starken neu (0,97^%d = %.1f %% der Lücken) – diese Zeile ist deshalb nicht Teil des Prüfpunkts."
          % (tf.N_STARK, tf.N_STARK, 100 * 0.97 ** tf.N_STARK), ""]
    if k_n:
        merke("K: ein starker Sender hebt die Schwelle für den schwachen mit Regel 2 um höchstens 1 dB (Anteil starker "
              "Referenzen 0,5 und 0,875; stark 33, 35, 41 dB)", k_ok, "größte Anhebung %+.2f dB über %d Punkte" % (k_max, k_n))
    # ---------------------------------------------------------------------------------------------- U
    K_ = [int(k) for k in tf.TRAEGER]
    w += ["U  Tontafel 4 mit dem Rauschbuckel von LP3 (Rauschfaktor je |k| aus BUCKEL_LP3 im Tonsymbol UND in den "
          "Referenzen); Fehlalarm je Platz ohne Sender"]
    for name in ("nur Rauschen", "REF +10 dB"):
        c = get("U", "fa", name)
        if c is None:
            continue
        for nr in (1, 2):
            fa = c["fa_i%d" % nr]
            je_k = {a: (fa[K_.index(-a)] + fa[K_.index(a)]) / (2.0 * c["sym"]) for a in range(1, 23)}
            w.append("   Referenzen %-13s Regel %d, Lage %+.2f dB: |k| = 1 … 6: %s; |k| ≥ 7 im Mittel %.2e" % (
                name, nr, c["lage%d" % nr] / c["sym"], " ".join("%.2e" % je_k[a] for a in range(1, 7)),
                sum(je_k[a] for a in range(7, 23)) / 16.0))
        fa = c["fa_i2"]
        for tafel in (3, 4):
            T = tf.tontafel(tafel)
            r = [fa[int(T.ton_traeger[t])] / float(c["sym"]) for t in range(tf.NT)]
            q_max, q_t = max((r[t], t) for t in range(8))
            frei = list(T.sr_folge)
            s_max, s_t = max((r[t], t) for t in frei)
            w.append("     Tafel %d, Regel 2: Quittungstöne 0 … 7: %s (größter %.2e auf Ton %d, k = %+d); vergebbare "
                     "SR-Töne: größter %.2e auf Ton %d (k = %+d), Mittel %.2e; gesperrte: größter %.2e" % (
                         tafel, " ".join("%.1e" % r[t] for t in range(8)), q_max, q_t, int(T.ton_k[q_t]), s_max, s_t,
                         int(T.ton_k[s_t]), sum(r[t] for t in frei) / len(frei),
                         max(r[t] for t in T.sr_gesperrt)))
            if tafel == 4:
                o2q = max(_o2(fa[int(T.ton_traeger[t])], c["sym"]) for t in range(8))
                gut5 = frei[:20]                            # die ersten 20 der Vergabefolge (alle auf |k| ≥ 5)
                o2s = max(_o2(fa[int(T.ton_traeger[t])], c["sym"]) for t in gut5)
                r4 = max(r[t] for t in frei[20:])
                merke("U: Tafel 4 mit Buckel, Referenzen %s: Fehlalarm je Quittungston und je SR-Ton der ersten 20 der "
                      "Vergabefolge ≤ 1e-3 (obere 2σ-Grenze ≤ 1,25e-3)" % name, o2q <= 1.25e-3 and o2s <= 1.25e-3,
                      "Quittung %.2e, SR %.2e (obere Grenzen); die letzten zwei der Folge (k = ∓4, am Rand des Buckels): "
                      "%.2e" % (o2q, o2s, r4))
            else:
                merke("U: Tafel 3 mit Buckel zeigt den Befund 1 von LP3 (Ton 5 auf k = −1 und Ton 22 auf k = +1 über "
                      "1 %%), Referenzen %s" % name, r[5] > 0.01 and r[22] > 0.01, "Ton 5 %.2e, Ton 22 %.2e (LP3 ohne UE: "
                      "4,3e-2 und 4,8e-2)" % (r[5], r[22]))
    w += ["   verpasster Quittungston (ein Ton, ±100 Hz, Versatz −2 … +2, Referenzen +10 dB, Regel 2, mit Buckel):",
          "   %-8s %-6s %s" % ("Tafel", "Es/N0", " ".join("Ton %d    " % t for t in range(8)))]
    vmax = {}
    for tafel in (3, 4):
        for es in (-4.0, -3.0, -2.0):
            cs = [get("U", "verp", tafel, t, es) for t in range(8)]
            if any(c is None for c in cs):
                continue
            rs = [rate(c["verp"], c["sym"]) for c in cs]
            vmax[(tafel, es)] = (max(rs), min(rs))
            w.append("   %-8d %+5.0f  %s" % (tafel, es, " ".join("%.2e " % r for r in rs)))
    if (4, -3.0) in vmax and (3, -3.0) in vmax:
        merke("U: bei −3 dB verpasst Tafel 4 keinen Quittungston öfter als das Doppelte des besten; Tafel 3 verliert auf "
              "Ton 5 (k = −1)", vmax[(4, -3.0)][0] <= 2.0 * vmax[(4, -3.0)][1] and vmax[(3, -3.0)][0] > 2.0 * vmax[(3, -3.0)][1],
              "Tafel 4: %.2e … %.2e; Tafel 3: %.2e … %.2e" % (vmax[(4, -3.0)][1], vmax[(4, -3.0)][0], vmax[(3, -3.0)][1],
                                                            vmax[(3, -3.0)][0]))
    w += ["   T1 neben einem UL-Datensender (letztes Datensymbol von U0 | leer | Referenz von U1, ±100 Hz, ohne Buckel; "
          "Befund C2.14: der Auslauf des Sendetiefpasses trifft die Bandränder): falsche Quittung in T1",
          "   %-10s %12s %12s %12s %12s   Meldungen je Träger k = −22, −21, −16, −15, −8, −7" % (
              "Es/N0", "T3 B/F", "T4 B/F", "T3 E", "T4 E")]
    t1_ok, t1_n = True, 0
    for es_d in (30.0, 34.0, 40.0):
        c = get("U", "t1", es_d)
        if c is None:
            continue
        t1_n += 1
        t1_ok &= c["fq4"] <= c["fq3"]
        w.append("   %-10s %s %s %s %s   %s" % ("%.0f dB" % es_d, fr(c["fq3"], c["sym"], 12), fr(c["fq4"], c["sym"], 12),
                                               fr(c["fqe3"], c["sym"], 12), fr(c["fqe4"], c["sym"], 12),
                                               " ".join("%.1e" % (c["fa_i"][K_.index(k)] / float(c["sym"]))
                                                        for k in (-22, -21, -16, -15, -8, -7))))
    if t1_n:
        merke("U: falsche Quittung in T1 neben einem Datensender ist mit Tafel 4 nicht häufiger als mit Tafel 3 "
              "(Quittungsträger weg vom Bandrand)", t1_ok, "%d Pegel" % t1_n)
    w += ["   Quittungspaar der Tafel 4: Ton 2 (k = +8) gesendet, ±100 Hz, Versatz −2 … +1; Ton 3 (k = +7, dieselbe "
          "Ressource: „richtig und SR“) leer",
          "   %-10s %12s %12s %12s %14s" % ("Pegel", "Ton 2 verp.", "Ton 3 erk.", "FA je Ton", "f. Quittung")]
    p_ok, p_n, p_max = True, 0, 0.0
    for pegel in (10.0, 20.0, 30.0):
        c = get("U", "paar", pegel)
        if c is None:
            continue
        p_n += 1
        p_max = max(p_max, rate(c["paar"], c["sym"]))
        p_ok &= _o2(c["paar"], c["sym"]) <= 3e-3
        w.append("   %-10s %s %s %s %s" % ("%.0f dB" % pegel, fr(c["verp"], c["sym"], 12), fr(c["paar"], c["sym"], 12),
                                           fr(c["fa"], c["sym"] * 40, 12), fr(c["fq"], c["sym"], 14)))
    if p_n:
        merke("U: der Nachbarton im Quittungspaar (falsches „und SR“) bleibt ≤ 3e-3 (obere 2σ-Grenze; Ziel wie Plan §5.2 "
              "für den leeren Ton zwischen zwei Sendern)", p_ok, "größte Rate %.2e über %d Pegel" % (p_max, p_n))
    w += ["", "P  Prüfpunkte"]
    for name, ok, text in pruef:
        w.append("   %-4s %s – %s" % ("PASS" if ok else "FAIL", name, text))
    nf = sum(1 for _, ok, _ in pruef if not ok)
    fehlen = sorted(set(p["teil"] for p in P if get(*p["schluessel"]) is None))
    w += ["", "SCHLUSS C3 %s: %d Prüfpunkte, %d nicht bestanden%s" % (
        "PASS" if nf == 0 and not fehlen else ("FAIL" if nf else "UNVOLLSTÄNDIG"), len(pruef), nf,
        "" if not fehlen else "; Teile mit fehlenden Punkten: %s" % ",".join(fehlen))]
    os.makedirs(os.path.dirname(os.path.abspath(aus)), exist_ok=True)
    with open(aus, "w", encoding="utf-8") as f:
        f.write("\n".join(w) + "\n")
    return w


def main_c3(argv):
    def arg(name, vorgabe):
        return argv[argv.index(name) + 1] if name in argv else vorgabe
    schnell = "--schnell" in argv
    faktor = float(arg("--faktor", "0.01" if schnell else "1"))
    prozesse = max(1, min(4, int(arg("--prozesse", "1" if schnell else "4"))))
    aus = arg("--aus", AUS_C3)
    spfad = arg("--speicher", SPEICHER_C3)
    lauf = int(arg("--lauf", "0"))
    teile = arg("--teile", C3_TEILE).replace(",", "")
    assert all(t in C3_TEILE for t in teile), "Teile %s und Teile des Stands C2 nicht in einem Aufruf mischen" % C3_TEILE
    P_alle = punkte_c3(faktor)
    sp = speicher_lesen(spfad)
    t0 = time.time()
    n_neu = 0
    if "--auswerten" not in argv:
        P = [p for p in P_alle if p["teil"] in teile]
        auftr = sorted([(p, lauf) for p in P], key=lambda a: -a[0]["n"] * (1 + a[0].get("k", 0)))
        if prozesse == 1:
            it = map(lauf_punkt_c3, auftr)
        else:
            from multiprocessing import Pool
            pool = Pool(prozesse)
            it = pool.imap_unordered(lauf_punkt_c3, auftr)
        for k, c in it:
            c["ng_ton"] = list(VORGABE)
            sp[_skey(faktor, lauf, k)] = c
            n_neu += 1
            if n_neu % 20 == 0:
                speicher_schreiben(spfad, sp)
        if prozesse > 1:
            pool.close()
            pool.join()
        speicher_schreiben(spfad, sp)
    dt = time.time() - t0
    R = {}
    for p in P_alle:
        k = _skey(faktor, lauf, p["schluessel"])
        if k in sp and list(sp[k].get("ng_ton", ())) == list(VORGABE):
            R[p["schluessel"]] = sp[k]
    n = sum(c["sym"] for c in R.values())
    zeit = sum(c.get("zeit", 0.0) for c in R.values())
    kopf = ("HNAP-NG Tonsymbole nach der Luftprobe 3 (C3.25) – ng/sim/ton_messung.py Teile %s; ausgewertet %s; Faktor %g, "
            "Lauf %d; %d von %d Punkten im Speicher, %d Tonsymbole, Rechenzeit der Punkte %.0f s; dieser Aufruf: %s, %d "
            "Punkte in %.0f s mit %d Prozess(en)" % (
                C3_TEILE, time.strftime("%Y-%m-%d %H:%M"), faktor, lauf, len(R), len(P_alle), n, zeit,
                " ".join(argv[1:]) or "(voll)", n_neu, dt, prozesse))
    w = bericht_c3(P_alle, R, kopf, aus)
    print("\n".join(w[-12:]))
    print("geschrieben: %s, Speicher %s" % (aus, spfad))
    return 0


def main(argv):
    def arg(name, vorgabe):
        return argv[argv.index(name) + 1] if name in argv else vorgabe
    if "--buckel" in argv:                        # C3.25: Rauschfaktoren je Träger aus einer Mitschrift ohne Sender
        i = argv.index("--buckel")
        z, gleich = buckel_text(argv[i + 1] if len(argv) > i + 1 and not argv[i + 1].startswith("--") else SPUR_LP3)
        print("\n".join(z))
        return 0 if gleich else 1
    if "--c3" in argv or ("--teile" in argv and any(t in C3_TEILE for t in arg("--teile", "").replace(",", ""))):
        return main_c3(argv)                      # C3.25: Teile N, J, K, U → ergebnis/ton_c3.txt
    if "--vektoren" in argv:
        ordner = arg("--vektoren", None)
        n, gleich, fl = vektoren(ordner, int(arg("--zahl", "16")))
        print("%d Fälle nach %s; Zusatzfälle deterministisch: %s" % (n, ordner, gleich))
        for j, d in enumerate(fl):
            print("  ton_%03d %-55s gültig=%d n_ref=%d erkannt=%s" % (
                j, d["name"], int(d["gueltig"]), d["n_ref"], ",".join(str(t) for t in np.nonzero(d["maske"])[0]) or "-"))
        return 0 if gleich else 1
    global VORGABE
    if "--vorgabe" in argv:                       # nur mit --auswerten: Speicher einer anderen NG_TON-Vorgabe auswerten
        assert "--auswerten" in argv, "--vorgabe nur zusammen mit --auswerten"
        VORGABE = tuple(int(x) for x in arg("--vorgabe", "").split(","))
    schnell = "--schnell" in argv
    faktor = float(arg("--faktor", "0.01" if schnell else "1"))
    prozesse = max(1, min(4, int(arg("--prozesse", "1" if schnell else "4"))))
    aus = arg("--aus", AUS)
    spfad = arg("--speicher", SPEICHER)
    lauf = int(arg("--lauf", "0"))
    teile = arg("--teile", "ABCDEFHLRS").replace(",", "")
    P_alle = punkte(faktor)
    sp = speicher_lesen(spfad)
    t0 = time.time()
    n_neu = 0
    if "--auswerten" not in argv:
        P = [p for p in P_alle if p["teil"] in teile and (p["gitter"] or "--gitter" not in argv)]
        auftr = sorted([(p, lauf) for p in P], key=lambda a: -a[0]["n"] * (1 + len(a[0]["sender"]) + len(a[0]["daten"])))
        if prozesse == 1:
            it = map(lauf_punkt, auftr)
        else:
            from multiprocessing import Pool
            pool = Pool(prozesse)
            it = pool.imap_unordered(lauf_punkt, auftr)
        for k, c in it:
            d = _zu_json(c)
            d["ng_ton"] = list(VORGABE)                   # Registervorgabe, unter der der Punkt gemessen wurde
            sp[_skey(faktor, lauf, k)] = d
            n_neu += 1
            if n_neu % 20 == 0:
                speicher_schreiben(spfad, sp)
        if prozesse > 1:
            pool.close()
            pool.join()
        speicher_schreiben(spfad, sp)
    dt = time.time() - t0
    R = ergebnisse(P_alle, sp, faktor, lauf)
    n = sum(c["sym"] for c in R.values())
    zeit = sum(c.get("zeit", 0.0) for c in R.values())
    kopf = ("HNAP-NG Tonsymbole (C2) – ng/sim/ton_messung.py; ausgewertet %s; Faktor %g, Lauf %d; %d von %d Punkten im "
            "Speicher, %d Symbole, Rechenzeit der Punkte %.0f s (%.0f Symbole/s je Prozess); dieser Aufruf: %s, %d Punkte "
            "in %.0f s mit %d Prozess(en)" % (
                time.strftime("%Y-%m-%d %H:%M"), faktor, lauf, len(R), len(P_alle), n, zeit, n / max(zeit, 1e-9),
                " ".join(argv[1:]) or "(voll)", n_neu, dt, prozesse))
    w = bericht(P_alle, R, kopf, aus)
    print("\n".join(w[-3:]))
    print("geschrieben: %s (+ .tsv), Speicher %s" % (aus, spfad))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
