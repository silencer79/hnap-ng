# Gegenprüfung Schlitz-RTL HNAP-NG (Sender, Referenzschätzer, Kanalfilter, Entzerrer, Demapper, Empfängerkette)

Stand 2026-11-27, zweiter Durchgang (der erste brach um 09:50 von außen ab). Läufe in `hnap.slice`, Platte 36 GB frei.

## Urteil

Das Ergebnis trägt. RTL und Festkommamodell rechnen in allen nachgebauten und allen eigenen Fällen Bit für Bit gleich,
auch an Wertegrenzen, an den Schwellen der Grobaufsicht, bei Reset in fünf Schlitzphasen und mit zufälligem
Anfangszustand aller Register. Die Verlustzahlen des Modells stimmen an zwei nachgemessenen Stufen, der Sender stimmt
mit schlitz.py überein, und beide Richtungen Gleitkomma ↔ Festkomma dekodieren. Schwächen liegen in den Prüfständen:
Zwei von drei eingebauten Fehlern finden die Prüfstände der Autoren nicht (F1, F2). Der Prüfstand rx_slot hat einen
Wettlauf beim Reset. Offen bleiben der Wertebereichsfehler +2^17 im Modell und die Zeitreserve von +0,747 ns.

## 1. Prüfstände der Autoren neu gebaut (Kopie in nachlauf/, log/nachlauf_*.log)

- tx_slot PASS checks=119 (33 s); ref_est PASS checks=57 (50 s); eq_demap PASS checks=88, mit Mutanten checks=108 (36 s).
- rx_slot PASS checks=218, 1 703 315 Werte je Hauptlauf (245 s); kette PASS checks=28 (32 s). Überall failed=0.
- Es sind echte Bitvergleiche gegen das Modell. Zusätzlich zählen die Prüfstände die Ereignisse je Schlitz (rx_slot
  Bedingungen 40–55: 64 Rohwerte, 896 FFT-Werte, 572 Y, E Softwerte geschrieben und gelesen), damit fällt auch ein
  fehlender oder doppelter Ausgang auf. Die Kette läuft mit BEOB = 0, also mit der synthetisierten Einstellung.

## 2. Eingebaute Fehler (Kopien in mut/, log/gp_faelle_fehler.json, log/gp_reset.json)

| Fehler | Sätze der Autoren (haupt, fehler, reset) | eigene Sätze |
|---|---|---|
| F1 Grobaufsicht `>=` statt `>` (ng_ref_est) | **nicht erkannt**, alle PASS | erkannt: eigen, 8 Fehler (k7, k9, k11) |
| F2 `voll` im Softwertpuffer ohne Reset | **nicht erkannt**, alle PASS | erkannt nur in rs_lesen und rs_voll (Abschn. 4) |
| F3 Schlitzzähler n läuft 15 → 0 um | erkannt, aber nur von 1 Prüfung (haupt, k9) | eigen, rst_*: nicht erkannt |

Ursache der Lücken: Kein Fall der Autoren trifft p_g genau auf GROB_SCHWELLE = 61 681. Ihr Reset fällt auf n0 + 476,
dann ist keine Bank des Softwertpuffers voll. F2 mit zufälligem Anfangszustand (+verilator+rand+reset+2) lief nicht
zu Ende; nach 9:49 min CPU habe ich den Lauf gestoppt (log/gp_faelle_f2zufall.log). Vermutete, nicht nachgewiesene
Ursache: Der Leser des Prüfstands holt E aus einem nicht geladenen, zufällig belegten Platz der Schlitztafel.

## 3. Eigene Fälle (gp_faelle.py eigen/zufall; 27 Schlitze, log/gp_faelle_eigen.log)

Verglichen wurden 485 716 Werte (128 Takte, mit fremden Aufträgen) und 394 901 Werte (390/391 Takte), 0 Fehler.
Mit zufälligem Anfangszustand liefen dieselben Sätze sowie haupt_128 (1 703 315 Werte) und reset_128 (42 209),
ebenfalls 0 Fehler (log/gp_faelle_zufall.json). Die Fälle:
- Pegel +12 / +18 dB (300 bzw. 927 von 1 936 Werten im Vollausschlag), −66 / −84 dB (max|s| 11 bzw. 1).
- Vollausschlag als Gleichsignal und als Nyquistfolge (SZ 0, PD 0, also Division durch null); Zeitlage ±4 (tau8 −33/+32).
- Ablage ±3 995, ±4 000 und +4 010 Hz sowie Vorwissen −3 950 Hz bei tatsächlich +3 990 Hz. −3 995 Hz wird zu
  +3 967,5 Hz geschätzt: das ist die Mehrdeutigkeit der Hälftenkorrelation bei ±4 000 Hz, im Modell genauso.
- Grobaufsicht genau an der Schwelle: p_g = ±61 681 ergibt verloren 0; ±61 682 und −2^17 ergeben verloren 1.
- 8 Schlitze im Abstand 952 mit den Stufen 0, 14, 3, 12, 7, 9, 13, 1 und je Schlitz anderen Schaltern; der Kontext
  läuft über den Prüfling, am Ende ist n = 8.
- Sender: alle 8 Läufe der Autoren mit 2 Startwerten im zufälligen Anfangszustand, 16 von 16 PASS (log/gp_tx_zufall.log).

## 4. Reset in den Phasen, die die Autoren nicht treffen (gp_reset.py, log/gp_reset.json)

Aufbau: Schlitz A (Stufe 10) mit Reset, danach Schlitz B (Stufe 13), 128 Takte je Abtastwert. Zeiten nach TS13 aus dem
Lauf ohne Reset: a_valid 1 579, kout 1 587, E1 fertig 2 147, Commit 5 288, Lesen bis ≈ 8 413 Takte.

| Fall | Reset (Takte nach TS13) | Original | F2 |
|---|---|---|---|
| rs_e1 | 1 536 (E1, vor a_valid) | PASS, 28 779 Werte | PASS (Bank leer, also nicht sichtbar) |
| rs_e2 | 3 840 (Demapper) | B fehlerfrei | wie Original |
| rs_lesen | 7 040 (Decoder liest) | B fehlerfrei | erkannt: Bedingung 49 an B |
| rs_voll | 7 040, Leser angehalten | B fehlerfrei | erkannt: Bedingung 31 an A, 49 an B |

Bei rs_e2, rs_lesen und rs_voll meldet der Prüfstand für A nur, was er nicht ausdrücken kann (A hatte schon
kout_valid): Bedingungen 11–13, 50, 52, 55, beim Lesen 31, dazu den Wachhund.
**Wettlauf im Prüfstand rx_slot:** Löst der Reset aus, während der Leser arbeitet, leert tb_rx_slot.v:424-428 die
Warteschlange schon im Auslösetakt. Danach übernimmt der Leser noch r_valid von vor dem Reset (:769-771) und zählt
Antworten, die noch unterwegs sind (:762). Das ergab 4 672 bzw. 6 396 Scheinfehler, auch an B
(log/gp_reset_lauf1_wettlauf.*, lauf2_*). In der Kopie build/tb_rx_slot_rs.v ruht der Leser im Auslösetakt und in
den 4 Resettakten; dann verschwinden die Scheinfehler. Der Fehler liegt im Prüfstand, nicht im RTL.

## 5. Festkommamodell und Sender gegen Gleitkomma

Verlust, mit eigenen Startwerten nachgemessen, gepaart, log-linear auf 1 % Blockfehler (gp_verlust.py):
- Stufe 0 (80 000 Blöcke je Punkt, −0,85 … −0,1 dB): G −0,41, F −0,41 dB, Verlust +0,00 dB. Bericht: −0,37 ± 0,05 /
  −0,35 ± 0,07 / +0,02. Bei −0,35 dB: 617 Blöcke in beiden falsch, 63 nur in G, 65 nur in F (log/gp_verlust_0.log).
- Stufe 14 (24 000 je Punkt): G 23,55, F 23,55 dB, Verlust +0,01 dB; Bericht 23,53 / 23,53 / 0,00 (log/gp_verlust_14.log).
- „verlust 0 rc = 1" im Vorlauf war ein Skriptfehler (negativer Startwert in einer früheren Fassung), kein Befund.

Sender (gp_sender.py, log/gp_sender.log, 0 Fehler; Tafeln: gp_rom.py PASS, log/gp_rom.log):
- Raster aller 15 Stufen gleich schlitz.Schlitz.sende: Zellreihenfolge, Referenzfolge, Pilotlage −17/−6/6/17 mit
  Vorzeichen, Nullplätze. max|ΔX| ≤ 1,6e-6, Zeitsignal −79,8 … −80,2 dB.
- Gleitkomma-Sender → Festkomma-Empfänger (±1 500 Hz, Zeitlage ±1, −3 dB): 8 Stufen × 24 Schlitze, 0 Blockfehler.
- Festkomma-Sender mit und ohne G33 → schlitz.py: 8 Stufen × 16 Schlitze, 0 Blockfehler. An den Stufen 12 und 14 mit
  G33 gibt es je 1 harte Fehlentscheidung von 66 560; das macht die Formung (Fehlervektor −36,4 dB).

## 6. Synthesefähigkeit (gp_synth.tcl, nur synth_design, out of context; synth/rx, synth/tx; log/lint/)

- verilator --lint-only -Wall: tx 0 Meldungen, rx mit BEOB = 1 0 Meldungen, alle Einzelmodule 0. Mit BEOB = 0 kommen
  17 UNUSEDSIGNAL in ng_eq, nur von Beobachtungsregistern.
- ng_rx_slot: 0 Latches; 6 RAMB36 (zbuf, FFT, 3 × Softwertpuffer, V-Tafel) und 2 RAMB18 (Ringpuffer, NCO-ROM) wie
  berichtet. Kein Speicher wurde in Register aufgelöst; 18 kleine Speicher liegen als LUT-RAM. Die 12 DSP der neuen
  Module haben alle A-, B-, M- und P-Register ≥ 1, die 5 DSP des eingefrorenen Bestands nicht.
- ng_tx_slot: 0 Latches, 1 RAMB36 + 1 RAMB18. Der DSP in ng_txlp hat A/B/M/P = 1; die FFT-DSP des Bestands haben
  kein M- und kein P-Register.
- Synth 8-6901: `pilv` wird in ng_eq.v:810-811 benutzt und erst in :813 deklariert (Icarus -g2001 nimmt es an).
  Synth 8-6014: `pe1_reg` entfällt, weil o_e0 = o_e1 (ng_eq.v:674/678); das schadet nicht.
- Rücksetzung: Mit zufälligem Anfangszustand bestehen alle Läufe (Abschnitt 3); kein Ausgang hängt an fehlendem Reset.

## 7. Befunde

1. Modell, Wertebereich (durch Lesen bestätigt): Hg und hg (ng/sim/schlitz_fest.py:625-626, :650-651) und zp (:684)
   sind ungesättigt und erreichen +2^17. Der Kontext läuft auf 18 bit um (kout_hg, schlitz_vektoren.py:133), dabei
   kippt das Vorzeichen von hg. Die Prüfstände bilden den Umlauf nach (run_rx_slot.py:134), deshalb meldet keiner den
   Fehler. Die Entscheidung sat18 oder s19 im Modell steht aus.
2. Prüfstand rx_slot: Wettlauf beim Reset (Abschnitt 4).
3. Prüflücken der Autoren: Grenzfall der Grobaufsicht (F1) und Reset bei voller Bank (F2); den Zähler n bei 15 (F3)
   deckt nur eine einzige Prüfung ab.
4. Kleinigkeit: In ng_eq.v:810-811 wird `pilv` vor der Deklaration benutzt; das ist nicht streng Verilog-2001.

## 8. Offen

- Zeitreserve rx +0,747 ns (Ziel +1,5) und tx +1,532 ns: nur aus den Berichten der Autoren gelesen, nicht nachgebaut.
- Die Resetfälle laufen nur mit 128 Takten je Abtastwert und mit einem Stufenpaar (10, 13).
- Nicht entschieden: Softwert-Skala 2,83 statt 4 (64QAM, 256QAM), komplex = 0 ist keine reine Phasengerade, Befund 1.
- Nicht gemessen: Fehlalarmrate der Grobaufsicht, Doppler und Phasenrauschen, Gleichanteil; Einbau ins Gesamtdesign.

## Wiederholen

`systemd-run --user --scope --quiet --collect --slice=hnap.slice -- env OMP_NUM_THREADS=1 python3 <skript>` in diesem
Ordner mit gp_sender.py, gp_rom.py, `gp_verlust.py 0 80000 -0.85 -0.6 -0.35 -0.1`, `gp_verlust.py 14 24000 23.28
23.53 23.78`, `gp_faelle.py eigen|fehler|zufall`, gp_reset.py, gp_tx_zufall.py. Nachläufe: `bash nachlauf/alle.sh
tx_slot ref_est eq_demap rx_slot kette`. queue1.sh und queue2.sh stammen aus dem Vorlauf; die Teile von queue2 liefen einzeln.
