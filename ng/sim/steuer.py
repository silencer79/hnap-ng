#!/usr/bin/env python3
"""steuer.py – Modell der neuen Steuerkanäle von HNAP-NG (Stufe C): Steuerwort (DCI) mit Blindsuche, Tonsymbol,
Systemblock und Zufallszugriffsanfrage (RA). numpy, stapelweise über B Blöcke. Grundlage: ng/mac/protokoll_entwurf.md
(PE) §2.2–2.5 mit den 44-Träger-Größen aus ng/fpga/einbau_plan.md §3. Messung: steuer_messung.py → ergebnis/steuer.txt.

Aufrufe:
  python3 steuer.py --selbsttest     Prüfungen 1–9 (alte Lage) und 10–13 (neue Lage, selbsttest_c), letzte Zeile
                                     „STEUER_MODELL PASS" oder „… FAIL"; mit --nur-alt nur 1–9 (rund 20 s)
  python3 steuer.py --tabelle        festgelegte Tafeln (Ratenanpassung, Kandidaten, Tonzuordnung) im Klartext

Zwei Lagen des Steuerbereichs: die alte (Entwurf PE, vier SE vor der Referenz; Abschnitte „Raster“ bis „Tonsymbol“,
Messung ergebnis/steuer.txt) und die neue, die gebaut wird (ng/fpga/einbau_plan_c.md §0 Nr. 1; Abschnitt „Neue Lage“
unten, Messung ergebnis/steuer_c.txt). Die neue Lage nutzt Kodierer, Ratenanpassung, Dekoder, Kanal und den
Referenzteil von schlitz_fest unverändert mit.

================================================================================================== Raster
  Aus schlitz_fest.py übernommen: Träger k = −22 … −1, +1 … +22 (Index i = 0 … 43), Piloten i = 5, 16, 27, 38, die
  übrigen 40 Träger sind Datenträger. NG-Referenzsymbol (REF) = Symbol 0 des Datenschlitzes (22 gerade Träger).
  Kurzer Block = n Symbole mit je 40 Datenzellen + 4 Piloten (wie ein Datensymbol des Schlitzes); Pilotvorzeichen des
  n-ten Symbols eines Blocks = Zeile n der Pilottafel des Schlitzes (schlitz_fest.PIL[n]); Zelle j = 40·n + Lage
  unter den 40 Datenträgern (aufsteigende Frequenz). Lage der Blöcke, gezählt in Symbolen ab dem REF (LAGE):
      Steuerelemente SE0 … SE3 = DL 0 … 3, REF = DL 4 (Referenz von D0)        → −4, −3, −2, −1   (vor dem REF)
      RA-Anfrage UL-SF0 54 … 57, REF in UL-SF0 53 (einbau_plan.md §3)          → +1 … +4          (hinter dem REF)
      Systemblock DL-SF0 50 … 58, REF in DL 49 (PE:41)                          → +1 … +9

================================================================================================== Formate
  Steuerwort (Format Z/G)  20 Nutzbit + CRC-16, die 16 Prüfbit XOR Kennung des Empfängers (EK, MSB zuerst) = 36 bit;
                           AL1 / AL2 / AL4 = 1 / 2 / 4 SE = 40 / 80 / 160 Zellen = E = 80 / 160 / 320 Kodebit
  Systemblock              48 Nutzbit + CRC-16 (ohne Verknüpfung) = 64 bit; 9 Symbole = 360 Zellen, E = 720
  RA-Anfrage               24 + 2 Nutzbit + CRC-8 = 34 bit; 4 Symbole = 160 Zellen, E = 320
  CRC wie TS 36.212 §5.1.1: Register 0 am Anfang, Nutzbits MSB zuerst, Prüfbits angehängt (höchstwertiges zuerst);
  CRC-16 g = D^16 + D^12 + D^5 + 1 (0x1021), CRC-8 g = D^8 + D^7 + D^4 + D^3 + D + 1 (0x9B).
  QPSK: Zelle j = ((1 − 2e_2j) + j(1 − 2e_2j+1))/√2 (TS 38.211, wie qam.py); Zellenleistung 1 wie eine Datenzelle.

================================================================================================== Kodes (tail-biting, K = 7)
  Generatoren in der Schreibweise von TS 36.212 Bild 5.1.3-1 (höchstwertige Stelle = aktuelles Eingangsbit):
    T3  Rate 1/3: G0 = 133, G1 = 171, G2 = 165 (oktal) wie der LTE-PDCCH.
    T2  Rate 1/2: die zwei Polynome von hnap_viterbi27 (0x6D, 0x4F, dort neuestes Bit = niederwertigstes Bit), in der
        obigen Schreibweise 133 und 171 – also genau die ersten beiden Ströme von T3 (im Selbsttest gegen conv27.py).
  Tail-biting: das Schieberegister startet mit den letzten 6 Nutzbits, Anfangszustand = Endzustand, keine Endbits.
  Ratenanpassung (für T3 und T2 gleich, TS 36.212 §5.1.4.2 für Faltungskodes): je Strom d^(i) (D = K Bit)
  Teilblock-Verschachteler mit 32 Spalten, R = ⌈D/32⌉ Zeilen, N_D = 32·R − D Füllstellen vorn, zeilenweise
  geschrieben, Spalten nach P = (1, 17, 9, 25, 5, 21, 13, 29, 3, 19, 11, 27, 7, 23, 15, 31, 0, 16, 8, 24, 4, 20, 12,
  28, 2, 18, 10, 26, 6, 22, 14, 30) getauscht, spaltenweise gelesen → v^(i). Ringpuffer w = [v^(0), v^(1) (, v^(2))];
  e_k = k-tes Nicht-Füllbit beim zyklischen Lesen von w ab Stelle 0, k = 0 … E − 1. Für E < n·K entfallen die Bits am
  Ende des Puffers (T3-AL1: 28 der 36 Bits von Strom 2 – AL1 ist damit fast der Kode T2), für E > n·K wird ab dem
  Anfang wiederholt. Folge: die ersten 80 Bit eines AL2- oder AL4-Wortes sind das AL1-Wort, die ersten 160 Bit eines
  AL4-Wortes das AL2-Wort (Kandidaten mit gleichem Anfang liefern denselben Inhalt). Empfangsseitig werden die
  Softwerte wiederholter Bits addiert, punktierte Bits bekommen 0 (bzw. die Löschung 127).

================================================================================================== Empfang
  Fassung „bekannt" (Gleitkomma): Fenster ab Symbolbeginn + CP − RUECK, FFT/√(64·64/44), wahrer Kanal H_k (Phase und
      Rampe der Fensterlage), wahre Rauschleistung N0 je Zelle, keine Ablage.
  Fassung „geschätzt" (Festkomma bis Y, H, nn): Abtaststrom s16 (schlitz_fest.strom_aus_gleit), dann
      schlitz_fest.empfange(…, bis = "R8", mitteln = 0) am REF: Ablage Δθ (R3), Kanal H auf 44 Trägern mit Wiener-
      Glättung (R4–R8), Rauschsumme nn der 22 ungeraden Träger. Vorwissen: „Ablage bekannt" = Kontext mit n = 1 und
      dtheta = wahre Ablage (nachgeführtes Gerät, ohne Kanalmittelung); „Ablage unbekannt" = Kontext n = 0, Δθ aus den
      Hälften des REF wie im Anfangsschlitz. Die Symbole des Blocks lädt schlitz_fest.lade mit demselben Δθ, FFT wie
      im Schlitz, Y = sat(schieb(X, SH_Y + e_s − e_ref)) (D1). Ab hier Gleitkomma:
      Pilotkorrektur je Blocksymbol n (KORREKTUR): zp_n = Σ_p PIL[n,p]·Y_n,p·conj(H_p) / Σ_p |H_p|²;
          "keine":  g_n = 1
          "mittel": g_n = Σ_n zp_n / N (ein komplexer Faktor für den Block)
          "dreh":   Steigung a = arg Σ_n zp_n·conj(zp_{n−1}), g_n = e^{ja(n − n̄)}·(1/N)·Σ_n zp_n·e^{−ja(n − n̄)}
          "gerade": komplexe Ausgleichsgerade g_n = g0 + g1·(n − n̄) durch die zp_n
          "wiener": dieselbe Gerade, zum Wert 1 hin gewichtet: g_n = 1 + w0·(g0 − 1) + w1·g1·(n − n̄),
                    w0 = τ0/(τ0 + v/N), w1 = τ1/(τ1 + v/Σ(n − n̄)²), v = n0/Σ_p|H_p|² (Rauschvarianz eines zp_n),
                    τ0 = 0,15, τ1 = 0,03. Schätzung mit Rechenweg: Schwund 90 Hz ändert g um ≈ 0,09 je Symbol
                    (|dg/dp|eff ≈ 0,63, dp = 2π·90·68/256000 = 0,15 je Symbol), über 2,5 Symbole Abstand ≈ 0,24, also
                    τ1 ≈ 0,01 und τ0 ≈ 0,06 für den Betrag 1; größer gewählt, weil die Fehler im Schwundloch entstehen,
                    wo die Änderung gegen den REF relativ größer ist. Teil K, AL4 T3, 4000 Blöcke: τ 0,06/0,01 | 0,15/0,03
                    | 0,3/0,06 → (ii) −3 dB 33 | 48 | 91 Fehler, Schwund 90 Hz +6 dB 41 | 13 | 6.
      Festgelegt (KORREKTUR_VORGABE): mit Vorwissen der Ablage "wiener", ohne "dreh". Teil K (ergebnis/steuer.txt):
      mit Vorwissen ist "wiener" im Rauschen fast so gut wie "keine" (AL4 −3 dB: 48 gegen 45 von 4000, "mittel" 211,
      "dreh" 831) und im Schwund fast so gut wie die beste Art (AL4 90 Hz +6 dB: 13, "gerade" 11, "keine" 190); ohne
      Vorwissen ist "dreh" die einzige brauchbare Art (Systemblock 0 dB: 14 von 4000, "gerade" 991, "wiener" 1046).
      Softwert je Bit (positiv = Bit 0): L = 2√2·Re bzw. Im(Y·conj(H·g_n)) / n0,  n0 = nn/22 (bzw. N0 bei „bekannt").

================================================================================================== Dekoder
  Viterbi mit Umlauf (zyklischer Viterbi): das Gitter läuft über U·K Schritte (bzw. 8m + 6 ≥ U·K bei „fest“), Schritt
  t liest die Softwerte von Nutzbit (t mod K); ausgegeben werden die K Schritte ab ⌊(U − 1)·K/2⌋ (davor Einschwingen,
  danach Rückverfolgungstiefe).
  "gleit"  Gleitkomma-Metrik Σ (1 − 2c_i)·L_i (Maximum), Anfang alle Zustände 0, Rückverfolgung ab dem besten Zustand.
           U = UMLAEUFE = 4: Einschwingen und Rückverfolgung je 1,5·K ≥ 51 Schritte (> 5·(K_c − 1) = 30). Teil U
           (ergebnis/steuer.txt, Gauß-Softwerte, je 12 000 Blöcke, Punkte mit ≥ 60 Fehlern): U = 3 hat 2–11 % mehr
           Blockfehler als U = 4, U = 6 nur 1–5 % weniger; der exakte ML-Dekoder (64 Läufe mit festem Anfangs- =
           Endzustand, viterbi_ml) liegt 6–25 % darunter, in der 1-%-Schwelle 0,03 dB (T3-AL4), 0,04 dB (T3-AL1) bzw.
           0,10 dB (T2-AL1).
  "fest"   Arithmetik von hnap_viterbi27 (fpga_ng/rtl/hnap_viterbi27.v:6-17): Softbit u8 sb = clip(127 − round(Q·L),
           0, 254) mit L = Summe der Wiederholungen (127 = Löschung); Zweigmetrik metric = (Σ_i (c_i ? 255 − sb_i : sb_i)
           + 1) >> 5 für den Übergang s → 2s, die Gegenzweige mm = M − metric (M = 15 bei n = 2, 23 bei n = 3); Pfad-
           metriken Minimum, Anfang Zustand 0 = 0, sonst 63; Gleichstand → Vorgänger s; Schrittzahl 8m + 6 ≥ U·K,
           Rückverfolgung ab Zustand 0. U = UMLAEUFE_FEST = 6 (T2-Steuerwort: 222 Schritte ≤ DEPTH 2304): erst dann
           verschwinden die Nachteile des Anfangs mit Zustand 0 und der Rückverfolgung ab Zustand 0 (Teil U: U = 3 bis
           1,8-mal, U = 4 bis 1,19-mal, U = 6 höchstens 1,04-mal die Blockfehler mit Anfang 0 und bestem Endzustand).
           Für T2 bitgleich zu fpga/model/hnap_fxp/viterbi.decode_batch mit zyklisch gelesenen Softbits
           (Selbsttest 5): das vorhandene Modul dekodiert T2 ohne Änderung, nur mit zyklischer Softbit-Adresse
           (Softbit i ← Kodebit i mod 2K). T3 braucht 3 Softbits je Schritt und 9-bit-Pfadmetriken (Spanne ≤ 6·23 = 138).
           Der Verlust gegen „gleit“ kommt von der 4-bit-Zweigmetrik (>> 5), kaum von den 8-bit-Softwerten (Teil U:
           mit (Σ + 1) >> 0 1–10 %, mit >> 5 13–29 % mehr Blockfehler als „gleit“ mit U = 6). Q = SKALA_FEST = 24 für
           alle Formate (Teil Q, Bedingung ii, 6000 Blöcke je Punkt: Q = 16 und 24 gleichauf und besser als 8, 32
           und 48; T3-AL4 −3 dB: 199/113/102/124/168 Fehler für Q = 8/16/24/32/48).
  Blindsuche (Endgerät, je Unterrahmen): Kandidaten KANDIDATEN = AL1 in SE0, SE1, SE2, SE3; AL2 in {SE0, SE1},
  {SE2, SE3}; AL4 in {SE0 … SE3} (PE:62; Anordnung in den 4 Steuersymbolen mit 160 Zellen = 4 × AL1, 2 × AL2, 1 × AL4).
  Angenommen wird der erste Kandidat, dessen CRC XOR EK null ergibt; geprüft wird in der Reihenfolge der Tafel.

================================================================================================== Tonsymbol
  44 Töne, Ton n auf Trägerindex TON_TRAEGER[n] = (13·n) mod 44 (verteilt die Quittungstöne 0 … 7 über das Band).
  Ein Sender mit T Tönen legt die ganze Symbolleistung (44 Zellen) auf sie: Tonleistung 44/T je Zelle (bei T = 1
  +16,4 dB über der Datenzelle), Phase je Ton zufällig; Sendefilter G33 (schlitz_fest.g33) wie jeder NG-Sender.
  Erkennung (BS) nichtkohärent je Ton: Energie E_n = |Y_n|² im Fenster wie ein Datensymbol (ohne Ablagekorrektur) gegen
  die Schwelle c·N̂0. Rauschschätzung N̂0 = Mittel von M = 176 Rauschzellen: die 22 ungeraden Träger der letzten 8
  empfangenen Referenzsymbole (Sondierung UL 32, Schlitzreferenzen; im REF sind sie immer leer), gleitend nachgeführt –
  im Modell als unabhängige Schätzung N0·Γ(M, 1)/M. Schwelle c = M·(P_FA^(−1/M) − 1) = 7,05 (P_FA = 10⁻³ je Ton
  exakt für Rauschen; mit bekanntem N0 wäre c = −ln P_FA = 6,91).

================================================================================================== Neue Lage (C1.1)
  Lage (einbau_plan_c §0 Nr. 1): SE0 = DL 0, SE1 = DL 1, Steuerreferenz SREF = DL 2 (22 gerade Träger wie der REF),
  SE2 = DL 3, DL 4 = REF von D0 → SE bei LAGE_C = −2, −1, +1 Symbolen um die SREF; Pilotzeilen PIL[0], PIL[1], PIL[2]
  (ZEILE_C, slot-Feld). Sendestrom strom_c: DL 63 leer | SE0 | SE1 | SREF | SE2 | REF D0 | 13 Datensymbole D0 | leer.
  Bündelung (AL_C): AL1 je SE (40 Zellen, 80 Sendebit), AL2 = SE0 + SE1 (160), AL3 = SE0 + SE1 + SE2 (240); Sendebit j
  = Ring[j mod 72] (T2) bzw. Ring[j mod 108] (T3) in der Folge SE0, SE1, SE2, also e_0 … e_79 eines AL2- oder AL3-Worts
  = das AL1-Wort in SE0 und e_0 … e_159 des AL3-Worts = das AL2-Wort.
  Klassen (KLASSEN_C, §1.2): K0 hört SE0, SE1, SE2; KU (sendet U2) ohne SE2; KT (Ton in T2) nur SE2. Die SREF hören alle.
  Kandidaten (KANDIDATEN_C, §2.1 Nr. 8): AL1 SE0, AL1 SE1, AL1 SE2, AL2 {SE0, SE1}, AL3 {SE0, SE1, SE2}; ausgewertet
  werden alle für die Klasse lesbaren (K0 5, KU 3, KT 1). Annahme (annahme_c): jedes Wort mit CRC XOR EK = 0 gilt,
  inhaltsgleiche Doppeltreffer zählen einmal (ein AL3-Wort trifft bei K0 dreimal: AL1 SE0, AL2, AL3).
  Empfang (empfang_c): SREF wie in der alten Lage mit schlitz_fest.empfange(bis = "R8", mitteln = 0) und dem Kontext
      (Vorwissen der Ablage: n ≥ 1 und dtheta; ohne: n = 0, Δθ aus den Hälften der SREF), Fenster −2, −1, +1 mit Δθ
      geladen, D1 wie gehabt. Dann Gleitkomma (Vorbild für das Festkommamodell C1.2):
      Pilotsumme je SE s:  zp_s = Σ_p PIL[s,p]·Y_s,p·conj(H_p) / Σ_p |H_p|²,  v = n0/Σ_p|H_p|²
      Maske M = gehörte SE der Klasse; Lagen l_s = LAGE_C[s], Schwerpunkt l̄ = Mittel der l_s über M, Δ_s = l_s − l̄
      "wiener" (Kontext n ≥ 1): g0 = Mittel_M zp,  g1 = Σ_M zp·Δ / S2,  S2 = Σ_M Δ² (K0 10/3, KU 1/2; KT: 0 → S2 = 1, g1 = 0;
                 anders als _korrektur der alten Lage, die max(Σ Δ², 1) nimmt – das halbierte bei KU die Steigung)
                 g_s = 1 + w0·(g0 − 1) + w1·g1·Δ_s,  w0 = τ0/(τ0 + v/|M|),  w1 = τ1/(τ1 + v/S2),  τ0 0,15, τ1 0,03
      "dreh"   (Kontext n = 0): g_s = e^{jaΔ_s}·Mittel_M(zp·e^{−jaΔ})
      Steigung a (steigung_c, beide Zweige; ENTSCHEIDUNG): a = arg Σ v_{k+1}·conj(v_k) über die Paare benachbarter Lagen
          (Abstand 1) der Folge „gehörte Lagen ∪ {0}“ mit v = zp bzw. v = 1 an der SREF (Lage 0). K0 nutzt (−2, −1),
          (−1, 0), (0, +1), KU (−2, −1), (−1, 0), KT (0, +1). Grund: KT hört nur ein SE – ohne die SREF als Stützstelle
          hätte KT keine Steigung, der Kontext liefe frei; die SREF ist der Bezug von H, ihr Wert ist 1 bis auf den
          gemeinsamen Schätzfehler von H (bei K0 hebt er sich in (−1, 0) und (0, +1) auf). Eindeutig bis ±π je Symbol
          = ±1882 Hz wie im Datenschlitz. Die Korrektur „wiener“ selbst nutzt a nicht (Gerade wie oben).
      Softwerte wie die alte Lage (L = 2√2·Re bzw. Im(Y·conj(H·g_s))/n0), nicht gehörte SE = 0.
  Kontext aus (kontext_c, Nachführung über Unterrahmen ohne Kanalmittelung, §2.1 Nr. 10): a18 = wrap18(round(a·2^18/2π)),
      n' = verloren ? 0 : min(n + 1, 15), dtheta' = verloren ? 0 : wrap32(Δθ + rshr(a18·KF68, 10 + min(SHTAB[n], 2))),
      cf' aus R3 (Grobaufsicht wie im Datenschlitz) – also dieselbe Formel und dieselben Gewichte 1, 1/2, 1/4, … wie der
      Datenschlitz, nur a stammt aus dem Steuerbereich. Messung (ii-n): eine Verbindung je Block, nur der Steuerbereich
      führt nach (ein ruhendes UE ohne Datenschlitze, ungünstigster Fall), in jedem Unterrahmen dieselbe Klasse.
  Piloten (ENTSCHEIDUNG, PILOTEN_IMMER_C = True): die BS sendet die 4 Piloten jedes SE in jedem Unterrahmen, auch ohne
      Steuerwort (einbau_plan_c §2.1 Nr. 3 sagt „Zellen je SE nur bei Belegung“ und lässt die Piloten offen). Ohne sie
      ist die Steigung eines leeren Steuerbereichs Zufall (Prüfung 13): ein ruhendes UE verlöre die Nachführung, und
      die Gerade über die Maske mittelte Rauschen ein, sobald ein gehörtes SE leer ist. Kosten: 12 Zellen je Unterrahmen.
"""
import math
import os
import sys

sys.dont_write_bytecode = True
HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)
import numpy as np                                # noqa: E402

import schlitz_fest as sf                         # noqa: E402

# ---------------------------------------------------------------------------------------------------- Raster
NFFT, CP, SYM, RUECK, FS = sf.NFFT, sf.CP, sf.SYM, sf.RUECK, sf.FS
TRAEGER = np.array(sf.TRAEGER)
NT = sf.NT                                        # 44
BIN = sf.BIN
PILOT_I, DATEN_I, ND = sf.PILOT_I, sf.DATEN_I, sf.ND
GERADE_I, UNGERADE_I = sf.GERADE_I, sf.UNGERADE_I
REF = (sf.REF_A + 1j * sf.REF_B).astype(np.complex128)       # 22 Werte, |REF|² = 2
PIL = sf.PIL                                      # (13, 4) Pilotvorzeichen; Zeile n für das n-te Blocksymbol
SKAL = float(sf._SL.skal)                         # Zeitsignal = IFFT·SKAL → mittlere Abtastleistung 1
RAND = 12                                         # leere Abtastwerte vor und nach dem Strom (Versatz bis ±RAND)

LAGE = {"SE": (-4, -3, -2, -1), "RA": (1, 2, 3, 4), "SB": tuple(range(1, 10))}
#                Nutzbit (mit CRC), Blockart, Zahl der Symbole
FORMATE = {"AL1": (36, "SE", 1), "AL2": (36, "SE", 2), "AL4": (36, "SE", 4), "SB": (64, "SB", 9), "RA": (34, "RA", 4)}
KANDIDATEN = (("AL1", (0,)), ("AL1", (1,)), ("AL1", (2,)), ("AL1", (3,)), ("AL2", (0, 1)), ("AL2", (2, 3)),
              ("AL4", (0, 1, 2, 3)))
KORREKTUR_VORGABE = {True: "wiener", False: "dreh"}                 # mit / ohne Vorwissen der Ablage, Teil K
UMLAEUFE = 4                                      # zyklischer Viterbi „gleit“
UMLAEUFE_FEST = 6                                 # „fest“ (Arithmetik von hnap_viterbi27): T2 222 Schritte
SKALA_FEST = {"AL1": 24.0, "AL2": 24.0, "AL4": 24.0, "SB": 24.0, "RA": 24.0}  # Q der Softbits u8, nach Teil Q
TON_TRAEGER = np.array([(13 * n) % NT for n in range(NT)])
# Tontafel 4 (C3.25, nach der Luftprobe 3; gilt mit symtab_ng4, Rechenvorschrift und Begründung im Kopf von ton_fest.py
# „Tafel 4“): Ton n auf Träger k = TON_K4[n] – kein Quittungston (0 … 7) und kein vergebbarer Anforderungston (8 … 29) auf
# k = ±1 … ±3; die Töne 2q, 2q + 1 einer Quittungsressource nebeneinander, die Ressourcen im Wechsel unter und über der
# Bandmitte; 30 … 37 Nachbarträger der Quittungstöne, 38 … 43 Bandmitte (beide gesperrt). TON_TRAEGER bleibt für den
# Stand C2 und die Stufe 1 (symtab_ng3); die Messungen dieser Datei rechnen weiter mit TON_TRAEGER.
TON_K4 = (-15, -16, 8, 7, -8, -7, 15, 16, -12, 12, -19, 19, -21, 21, -10, 10, -5, 5, -11, 11, -20, 20, -22, 22,
          -13, 13, -18, 18, -4, 4, -17, 17, -14, 14, -9, 9, -6, 6, -3, 3, -2, 2, -1, 1)
TON_TRAEGER4 = np.array([k + 22 if k < 0 else k + 21 for k in TON_K4])    # Trägerindex i je Ton (k aufsteigend, ohne 0)


def ton_traeger(tafel=3):
    """Ton n → Trägerindex der Tontafel 3 (Vorgabe, Stand C2) oder 4 (C3.25)"""
    return TON_TRAEGER4 if int(tafel) == 4 else TON_TRAEGER
M_RAUSCH = 176
P_FA = 1e-3

# Schwund der Strecke vom 2026-11-27 (ng/tb/m2/m2_system.py:25-27, angewandt wie ng/tb/m2/m2_main.cpp:314-346):
# g(t) = (1 + 0,76 e^{jp} + 0,21 e^{j(2,44 − p)} + 0,056 e^{j(−1,73 − 2p)}) / √(1 + 0,76² + 0,21² + 0,056²), p = 2πft + p0
SCHWUND = (0.76, 0.21, 2.44, 0.056, -1.73)


def bits_von(werte, w):
    """ganze Zahlen (B,) → Bits (B, w), MSB zuerst"""
    werte = np.asarray(werte, dtype=np.int64)
    return ((werte[:, None] >> np.arange(w - 1, -1, -1)[None, :]) & 1).astype(np.uint8)


def zahl_von(bits):
    """Bits (B, w) MSB zuerst → ganze Zahlen (B,)"""
    w = bits.shape[1]
    return (bits.astype(np.int64) << np.arange(w - 1, -1, -1)[None, :]).sum(1)


# ---------------------------------------------------------------------------------------------------- CRC
CRC16, CRC8 = 0x1021, 0x9B


def crc(bits, poly, w):
    """bits (B, n) → Prüfbits (B, w), MSB zuerst (Register 0 am Anfang, nicht gespiegelt)"""
    B, n = bits.shape
    reg = np.zeros(B, dtype=np.int64)
    m = (1 << w) - 1
    for t in range(n):
        fb = ((reg >> (w - 1)) & 1) ^ bits[:, t].astype(np.int64)
        reg = ((reg << 1) & m) ^ (fb * poly)
    return bits_von(reg, w)


def steuerwort(nutz, ek):
    """nutz (B, 20), ek (B,) → 36 bit"""
    return np.concatenate([nutz, crc(nutz, CRC16, 16) ^ bits_von(ek, 16)], axis=1)


def systemblock(nutz):
    return np.concatenate([nutz, crc(nutz, CRC16, 16)], axis=1)


def ra_anfrage(nutz):
    return np.concatenate([nutz, crc(nutz, CRC8, 8)], axis=1)


def kennung_aus(bits):
    """decodiertes Steuerwort (B, 36) → EK, die die CRC erfüllt (B,)"""
    return zahl_von(crc(bits[:, :20], CRC16, 16) ^ bits[:, 20:36])


def crc_gut(bits, art):
    if art == "SB":
        return (crc(bits[:, :48], CRC16, 16) == bits[:, 48:64]).all(1)
    if art == "RA":
        return (crc(bits[:, :26], CRC8, 8) == bits[:, 26:34]).all(1)
    raise ValueError(art)


# ---------------------------------------------------------------------------------------------------- Kodierer
KODES = {"T3": (0o133, 0o171, 0o165), "T2": (0o133, 0o171)}
_PAR = np.array([bin(x).count("1") & 1 for x in range(128)], dtype=np.uint8)


def _spiegel7(g):
    return int("{:07b}".format(g)[::-1], 2)


POLY = {k: tuple(_spiegel7(g) for g in v) for k, v in KODES.items()}      # neuestes Bit = Bit 0 (wie libfec/conv27)
assert POLY["T2"] == (0x6D, 0x4F) and POLY["T3"] == (0x6D, 0x4F, 0x57)


def kodiere(bits, kode):
    """bits (B, K) → Ströme (B, n, K), tail-biting"""
    B, K = bits.shape
    b = bits.astype(np.int64)
    zust = np.zeros(B, dtype=np.int64)
    for j in range(6):
        zust = (zust << 1) | b[:, K - 6 + j]
    aus = np.empty((B, len(POLY[kode]), K), dtype=np.uint8)
    for t in range(K):
        sr = ((zust << 1) | b[:, t]) & 0x7F
        for i, p in enumerate(POLY[kode]):
            aus[:, i, t] = _PAR[sr & p]
        zust = sr & 0x3F
    return aus


# ---------------------------------------------------------------------------------------------------- Ratenanpassung
P_TB = (1, 17, 9, 25, 5, 21, 13, 29, 3, 19, 11, 27, 7, 23, 15, 31, 0, 16, 8, 24, 4, 20, 12, 28, 2, 18, 10, 26, 6, 22,
        14, 30)
_RM = {}


def teilblock(D):
    """Teilblock-Verschachteler (36.212 §5.1.4.2.1): Ausgabefolge als Index in d (−1 = Füllstelle)"""
    R = -(-D // 32)
    y = np.full(R * 32, -1, dtype=np.int64)
    y[R * 32 - D:] = np.arange(D)
    return y.reshape(R, 32)[:, list(P_TB)].T.reshape(-1)


def rm_index(n, K, E):
    """Index in die Ströme (Strom i, Bit k → i·K + k) je gesendetem Kodebit e_0 … e_{E−1}"""
    if (n, K, E) not in _RM:
        v = teilblock(K)
        w = np.concatenate([np.where(v >= 0, i * K + v, -1) for i in range(n)])
        w = w[w >= 0]
        idx = w[np.arange(E) % len(w)]
        A = np.zeros((E, n * K), dtype=np.float32)          # Rückgewinnung: Summe der Wiederholungen
        A[np.arange(E), idx] = 1.0
        _RM[(n, K, E)] = (idx, A)
    return _RM[(n, K, E)]


def anpassen(stroeme, E):
    B, n, K = stroeme.shape
    idx, _ = rm_index(n, K, E)
    return stroeme.reshape(B, n * K)[:, idx]


def zurueck(llr, n, K):
    """Softwerte (B, E) → (B, n, K), Wiederholungen addiert, punktierte Bits 0"""
    _, A = rm_index(n, K, llr.shape[1])
    return (llr.astype(np.float32) @ A).reshape(llr.shape[0], n, K)


def qpsk(e):
    e = e.astype(np.float64)
    return ((1 - 2 * e[:, 0::2]) + 1j * (1 - 2 * e[:, 1::2])) / np.sqrt(2.0)


def sende_bits(bits, kode, E):
    """Nutzbits (B, K) → Zellen (B, E/2)"""
    return qpsk(anpassen(kodiere(bits, kode), E))


# ---------------------------------------------------------------------------------------------------- Viterbi
_NS = np.arange(64)
_PREV = np.stack([_NS >> 1, (_NS >> 1) | 32], axis=1)                    # (64, 2) Vorgänger für x = 0, 1
_SR = ((_PREV << 1) | (_NS[:, None] & 1)) & 0x7F


def _bitfolge(U, K):
    """(Schrittzahl, erster ausgegebener Schritt) des zyklischen Viterbi"""
    return U * K, ((U - 1) * K) // 2


def viterbi_gleit(Ld, kode, U=UMLAEUFE):
    """Ld (B, n, K) Softwerte (positiv = 0) → Nutzbits (B, K)"""
    B, n, K = Ld.shape
    S = np.stack([(1.0 - 2.0 * _PAR[_SR & p]) for p in POLY[kode]]).astype(np.float32)    # (n, 64, 2)
    bm0 = np.einsum("bnk,ns->bks", Ld, S[:, :, 0])                         # (B, K, 64)
    bm1 = np.einsum("bnk,ns->bks", Ld, S[:, :, 1])
    T, t0 = _bitfolge(U, K)
    pm = np.zeros((B, 64), dtype=np.float32)
    ents = np.empty((T, B, 64), dtype=bool)
    p0, p1 = _PREV[:, 0], _PREV[:, 1]
    for t in range(T):
        k = t % K
        c0 = pm[:, p0] + bm0[:, k]
        c1 = pm[:, p1] + bm1[:, k]
        e = c1 > c0
        ents[t] = e
        pm = np.where(e, c1, c0)
        if t % 32 == 31:
            pm -= pm.max(1, keepdims=True)
    zust = np.argmax(pm, axis=1)
    return _zurueckverfolgen(ents, zust, K, t0)


def _zurueckverfolgen(ents, zust, K, t0):
    T, B = ents.shape[:2]
    bits = np.empty((B, K), dtype=np.uint8)
    idx = np.arange(B)
    for t in range(T - 1, t0 - 1, -1):
        if t < t0 + K:
            bits[:, t % K] = zust & 1
        x = ents[t, idx, zust]
        zust = (zust >> 1) | (x.astype(np.int64) << 5)
    return bits


def softbits_fest(Ld, q):
    """Softwerte nach Addition der Wiederholungen → Softbits u8 des vorhandenen Viterbi (0 = sicher 0, 127 = Löschung)"""
    return np.clip(127 - np.round(Ld * q), 0, 254).astype(np.int64)


def viterbi_fest(sb, kode, U=UMLAEUFE_FEST, wie_fpga=True, schieb=5):
    """sb (B, n, K) Softbits 0 … 254 → Nutzbits (B, K); Arithmetik von hnap_viterbi27 (siehe Kopf).
    wie_fpga = False (nur Messung): Anfang alle 0, Rückverfolgung ab dem besten Zustand, U·K Schritte.
    schieb (nur Messung): Zweigmetrik (Σ + 1) >> schieb statt >> 5"""
    B, n, K = sb.shape
    C = np.stack([_PAR[(2 * np.arange(32)) & p] for p in POLY[kode]])     # (n, 32) Kodebit des Zweigs s → 2s
    assert all((p & 1) and (p & 64) for p in POLY[kode])                   # Gegenzweige = Komplement
    MX = (n * 255 + 1) >> schieb
    kost = np.where(C[None, :, None, :] == 1, 255 - sb[:, :, :, None], sb[:, :, :, None]).sum(1)  # (B, K, 32)
    met = (kost + 1) >> schieb
    mm = MX - met
    T = U * K
    if wie_fpga:
        T = 8 * (-(-(T - 6) // 8)) + 6                                   # Schrittzahl 8m + 6 wie job_nsteps
    t0 = ((U - 1) * K) // 2
    pm = np.full((B, 64), 63 if wie_fpga else 0, dtype=np.int64)
    pm[:, 0] = 0
    ents = np.empty((T, B, 64), dtype=bool)
    for t in range(T):
        k = t % K
        a, b = pm[:, :32], pm[:, 32:]
        m0 = a + met[:, k]
        m1 = b + mm[:, k]
        m2 = a + mm[:, k]
        m3 = b + met[:, k]
        d0 = m0 > m1
        d1 = m2 > m3
        neu = np.empty_like(pm)
        neu[:, 0::2] = np.where(d0, m1, m0)
        neu[:, 1::2] = np.where(d1, m3, m2)
        ents[t, :, 0::2] = d0
        ents[t, :, 1::2] = d1
        pm = neu - neu.min(1, keepdims=True)
    ende = np.zeros(B, dtype=np.int64) if wie_fpga else np.argmin(pm, axis=1)
    return _zurueckverfolgen(ents, ende, K, t0)


def viterbi_ml(Ld, kode):
    """exakter ML-Dekoder für tail-biting: 64 Läufe mit festem Anfangs- = Endzustand (nur zur Prüfung)"""
    B, n, K = Ld.shape
    S = np.stack([(1.0 - 2.0 * _PAR[_SR & p]) for p in POLY[kode]]).astype(np.float64)
    bm0 = np.einsum("bnk,ns->bks", Ld.astype(np.float64), S[:, :, 0])
    bm1 = np.einsum("bnk,ns->bks", Ld.astype(np.float64), S[:, :, 1])
    beste = np.full(B, -np.inf)
    aus = np.zeros((B, K), dtype=np.uint8)
    p0, p1 = _PREV[:, 0], _PREV[:, 1]
    idx = np.arange(B)
    for s0 in range(64):
        pm = np.full((B, 64), -1e30)
        pm[:, s0] = 0.0
        ents = np.empty((K, B, 64), dtype=bool)
        for t in range(K):
            c0 = pm[:, p0] + bm0[:, t]
            c1 = pm[:, p1] + bm1[:, t]
            e = c1 > c0
            ents[t] = e
            pm = np.where(e, c1, c0)
        wert = pm[:, s0]
        besser = wert > beste
        if besser.any():
            zust = np.full(B, s0, dtype=np.int64)
            bits = np.empty((B, K), dtype=np.uint8)
            for t in range(K - 1, -1, -1):
                bits[:, t] = zust & 1
                x = ents[t, idx, zust]
                zust = (zust >> 1) | (x.astype(np.int64) << 5)
            aus[besser] = bits[besser]
            beste = np.where(besser, wert, beste)
    return aus


def dekodiere(llr, kode, K, verfahren="gleit", q=None, U=None):
    """Softwerte (B, E) in Sendereihenfolge → Nutzbits (B, K)"""
    n = len(POLY[kode])
    Ld = zurueck(llr, n, K)
    if verfahren == "gleit":
        return viterbi_gleit(Ld, kode, U or UMLAEUFE)
    if verfahren == "fest":
        return viterbi_fest(softbits_fest(Ld, q), kode, U or UMLAEUFE_FEST)
    if verfahren == "ml":
        return viterbi_ml(Ld, kode)
    raise ValueError(verfahren)


# ---------------------------------------------------------------------------------------------------- Sender, Strecke
def _symbol_zeit(X):
    """X (B, P, 64) → Zeitsignal (B, P·68) mit Schutzzeit"""
    x = np.fft.ifft(X, axis=2) * SKAL
    return np.concatenate([x[:, :, -CP:], x], axis=2).reshape(X.shape[0], -1)


def datensymbol(zellen, n):
    """zellen (B, 40) → Raster (B, 64) des n-ten Blocksymbols (Piloten PIL[n])"""
    X = np.zeros((zellen.shape[0], NFFT), dtype=np.complex128)
    X[:, BIN[DATEN_I]] = zellen
    X[:, BIN[PILOT_I]] = PIL[n % PIL.shape[0]]
    return X


def strom(zellen, art, rng):
    """zellen (B, 40·N) des Blocks → (Sendestrom (B, L) mit Abtastleistung 1 je vollem Symbol, Beginn des REF im Strom).
    Umgebung: SE  leer | SE0 … SE3 | REF | 13 Datensymbole von D0 (zufällig) | leer
              RA  leer | REF | A0 … A3 | leer … (bis 14 Symbole ab dem REF)
              SB  leer | REF | S0 … S8 | 3 zufällige Symbole (Stelle von S0a/S0b/S1) | leer"""
    B = zellen.shape[0]
    lage = LAGE[art]
    vor = 1 + (4 if art == "SE" else 0)
    P = vor + 14 + 1
    X = np.zeros((B, P, NFFT), dtype=np.complex128)
    pr = vor
    X[:, pr, BIN[GERADE_I]] = REF
    for n, d in enumerate(lage):
        X[:, pr + d] = datensymbol(zellen[:, n * ND:(n + 1) * ND], n)
    fuell = {"SE": range(pr + 1, pr + 14), "RA": (), "SB": range(pr + 10, pr + 13)}[art]
    for p in fuell:
        z = qpsk(rng.integers(0, 2, (B, 2 * ND)))
        X[:, p] = datensymbol(z, p - pr - 1)
    x = _symbol_zeit(X)
    x = np.concatenate([np.zeros((B, RAND)), x, np.zeros((B, RAND))], axis=1)
    return x, RAND + pr * SYM


def kanal(x, rng, esn0_db, versatz=0, cfo_hz=0.0, schwund_hz=0.0, phase=True):
    """Sendestrom (B, L) → (Empfangsstrom, wahrer Kanal je Träger (B, 44) für die Fassung „bekannt").
    versatz: ganze Abtastwerte, um die das Signal später (positiv) eintrifft als erwartet (Zahl oder (B,));
    cfo_hz Ablage (Zahl oder (B,)); schwund_hz: periodische Verstärkung SCHWUND mit Zufallsphase; Es/N0 je Datenzelle."""
    B, L = x.shape
    v = np.broadcast_to(np.asarray(versatz, dtype=np.int64), (B,))
    r = np.empty_like(x, dtype=np.complex128)
    for w in np.unique(v):
        sel = v == w
        r[sel] = np.roll(x[sel], int(w), axis=1)
    ph = np.exp(2j * np.pi * rng.random(B)) if phase else np.ones(B, dtype=np.complex128)
    t = np.arange(L)
    r *= ph[:, None]
    if np.any(np.asarray(cfo_hz) != 0):
        r *= np.exp(2j * np.pi * np.reshape(np.asarray(cfo_hz, dtype=np.float64), (-1, 1)) / FS * t[None, :])
    if schwund_hz:
        a1, am1, pm1, am2, pm2 = SCHWUND
        p = 2 * np.pi * schwund_hz / FS * t[None, :] + 2 * np.pi * rng.random((B, 1))
        g = (1 + a1 * np.exp(1j * p) + am1 * np.exp(1j * (pm1 - p)) + am2 * np.exp(1j * (pm2 - 2 * p)))
        r *= g / np.sqrt(1 + a1 * a1 + am1 * am1 + am2 * am2)
    sig2 = 10 ** (-esn0_db / 10.0) * (NFFT / float(NT))
    r += np.sqrt(sig2 / 2) * (rng.standard_normal(r.shape) + 1j * rng.standard_normal(r.shape))
    Hk = ph[:, None] * np.exp(-2j * np.pi * TRAEGER[None, :] * (RUECK + v[:, None]) / NFFT)
    return r, Hk


# ---------------------------------------------------------------------------------------------------- Empfänger
TAU0, TAU1 = 0.15, 0.03                           # Vorgabevarianz von g0 − 1 und g1 für "wiener" (Kopf)


def _korrektur(Y, H, art_korr, n0=None):
    """Y (B, N, 44), H (B, 44) → g (B, N) nach KORREKTUR (Kopf)"""
    B, N = Y.shape[:2]
    if art_korr == "keine":
        return np.ones((B, N), dtype=np.complex128)
    Hp = H[:, PILOT_I]
    ph = np.maximum((np.abs(Hp) ** 2).sum(1), 1e-30)
    zp = (PIL[None, :N, :] * Y[:, :, PILOT_I] * np.conj(Hp)[:, None, :]).sum(2) / ph[:, None]
    n = np.arange(N) - (N - 1) / 2.0
    if art_korr.startswith("wiener"):
        t0_, t1_ = (TAU0, TAU1) if art_korr == "wiener" else (float(x) for x in art_korr.split(":")[1:])
        v = n0 / ph                                                         # Rauschvarianz eines zp_n
        g0 = zp.mean(1)
        s2 = max(float((n * n).sum()), 1.0)
        g1 = (zp * n[None, :]).sum(1) / s2
        w0 = t0_ / (t0_ + v / N)
        w1 = t1_ / (t1_ + v / s2)
        return 1 + (w0 * (g0 - 1))[:, None] + (w1 * g1)[:, None] * n[None, :]
    if art_korr == "mittel":
        return np.repeat(zp.mean(1, keepdims=True), N, axis=1)
    if art_korr == "dreh":
        a = np.angle((zp[:, 1:] * np.conj(zp[:, :-1])).sum(1)) if N > 1 else np.zeros(B)
        d = np.exp(1j * a[:, None] * n[None, :])
        return d * (zp * np.conj(d)).mean(1, keepdims=True)
    if art_korr == "gerade":
        g0 = zp.mean(1, keepdims=True)
        g1 = (zp * n[None, :]).sum(1, keepdims=True) / max(float((n * n).sum()), 1.0)
        return g0 + g1 * n[None, :]
    raise ValueError(art_korr)


def _llr(Y, H, g, n0):
    """Y (B, N, 44), H (B, 44), g (B, N), n0 (B,) → Softwerte (B, 80·N) in Zellreihenfolge"""
    Hs = H[:, None, DATEN_I] * g[:, :, None]
    z = Y[:, :, DATEN_I] * np.conj(Hs) * (2 * np.sqrt(2.0) / n0)[:, None, None]
    B, N = Y.shape[:2]
    aus = np.empty((B, N * ND, 2), dtype=np.float32)
    aus[:, :, 0] = z.real.reshape(B, -1)
    aus[:, :, 1] = z.imag.reshape(B, -1)
    return aus.reshape(B, -1)


def empfang_bekannt(r, n_ref, art, Hk, esn0_db):
    """Fassung „bekannt": Gleitkomma, wahrer Kanal und wahres N0 → Softwerte (B, 80·N)"""
    lage = LAGE[art]
    Y = np.empty((r.shape[0], len(lage), NT), dtype=np.complex128)
    for n, d in enumerate(lage):
        a = n_ref + SYM * d + CP - RUECK
        Y[:, n] = (np.fft.fft(r[:, a:a + NFFT], axis=1) / SKAL)[:, BIN]
    n0 = np.full(r.shape[0], 10 ** (-esn0_db / 10.0))
    return _llr(Y, Hk, np.ones(Y.shape[:2], dtype=np.complex128), n0)


def empfang_geschaetzt(r, n_ref, art, vorwissen=True, cfo_vorwissen_hz=0.0, korrektur=None, pegel_db=None,
                       zwischen=False):
    """Fassung „geschätzt": Festkomma-Abtaststrom, Schätzung aus EINEM REF mit schlitz_fest → Softwerte (B, 80·N).
    vorwissen = True: Ablage bekannt (cfo_vorwissen_hz), sonst aus den Hälften des REF (Anfangsschlitz)."""
    B = r.shape[0]
    if pegel_db is None:
        pegel_db = -6.0
    sr, si = sf.strom_aus_gleit(r, pegel_db=pegel_db)
    ktx = sf.Kontext(B)
    if vorwissen:
        ktx.n[:] = 1
        ktx.dtheta[:] = sf.wrap(np.round(np.asarray(cfo_vorwissen_hz) / FS * 4294967296.0).astype(np.int64), 32)
    Z = sf.empfange(sr, si, n_ref, 2, ktx, mitteln=0, bis="R8")
    yi, yq, e = sf.lade(sr, si, n_ref, list(LAGE[art]), Z["dtheta"])
    Xr, Xi = sf.v_fft64(yi, yq)
    d = (sf.FEST.sh_y + e - Z["e"][:, :1])[:, :, None]
    Yr = sf.sat(sf.schieb(Xr[:, :, BIN], d), sf.FEST.w_y)
    Yi = sf.sat(sf.schieb(Xi[:, :, BIN], d), sf.FEST.w_y)
    Y = Yr.astype(np.float64) + 1j * Yi.astype(np.float64)
    H = Z["H_r"].astype(np.float64) + 1j * Z["H_i"].astype(np.float64)
    n0 = np.maximum(Z["nn"].astype(np.float64), 1.0) / float(len(UNGERADE_I))
    g = _korrektur(Y, H, korrektur or KORREKTUR_VORGABE[bool(vorwissen)], n0)
    llr = _llr(Y, H, g, n0)
    if zwischen:
        return llr, dict(Z=Z, Y=Y, H=H, n0=n0, g=g)
    return llr


# ---------------------------------------------------------------------------------------------------- Formate senden
def zufall_nutz(rng, B, fmt):
    k = FORMATE[fmt][0]
    return rng.integers(0, 2, (B, {36: 20, 64: 48, 34: 26}[k]), dtype=np.uint8)


def block_bits(nutz, fmt, ek=None):
    if FORMATE[fmt][1] == "SE":
        return steuerwort(nutz, ek)
    return systemblock(nutz) if fmt == "SB" else ra_anfrage(nutz)


def E_von(fmt):
    return 80 * FORMATE[fmt][2]


# ---------------------------------------------------------------------------------------------------- Blindsuche
def blindsuche(llr_se, kode, ek, verfahren="gleit", q=None, kandidaten=KANDIDATEN):
    """llr_se (B, 320) der vier SE (SE0 … SE3 je 80 Softwerte) → (gefunden (B,), Nutzbits (B, 20), Kandidat (B,) oder −1,
    Treffer je Kandidat (B, 7)). Angenommen wird der erste Kandidat in der Reihenfolge der Tafel mit CRC XOR EK = 0."""
    B = llr_se.shape[0]
    gef = np.zeros(B, dtype=bool)
    nutz = np.zeros((B, 20), dtype=np.uint8)
    welch = np.full(B, -1, dtype=np.int64)
    treffer = np.zeros((B, len(kandidaten)), dtype=bool)
    for c, (fmt, se) in enumerate(kandidaten):
        llr = np.concatenate([llr_se[:, 80 * s:80 * (s + 1)] for s in se], axis=1)
        dec = dekodiere(llr, kode, 36, verfahren, q=(q or SKALA_FEST)[fmt] if verfahren == "fest" else None)
        ok = kennung_aus(dec) == ek
        treffer[:, c] = ok
        neu = ok & ~gef
        nutz[neu] = dec[neu, :20]
        welch[neu] = c
        gef |= ok
    return gef, nutz, welch, treffer


# ---------------------------------------------------------------------------------------------------- Tonsymbol
def ton_schwelle(m=M_RAUSCH, pfa=P_FA):
    return m * (pfa ** (-1.0 / m) - 1.0)


def toene(sender, esn0_db, B, rng, m=M_RAUSCH, g33=True, pfa=P_FA):
    """sender: Liste von dict(traeger=[Trägerindizes], pegel_db, versatz, cfo_hz) (Werte Zahl oder (B,)).
    Rückgabe: (erkannt (B, 44) je Trägerindex, Energie/N0 (B, 44), Schwelle/N0 (B,))"""
    L = 2 * RAND + 3 * SYM
    r = np.zeros((B, L), dtype=np.complex128)
    t = np.arange(L)
    h = sf.g33().astype(np.float64) / float(1 << sf.F_G33) if g33 else None
    for s in sender:
        tr = np.asarray(s["traeger"], dtype=np.int64)
        X = np.zeros((B, 1, NFFT), dtype=np.complex128)
        amp = np.sqrt(NT / float(len(tr))) * 10 ** (np.asarray(s.get("pegel_db", 0.0), dtype=np.float64) / 20.0)
        X[:, 0, BIN[tr]] = np.reshape(amp, (-1, 1)) * np.exp(2j * np.pi * rng.random((B, len(tr))))
        x = np.zeros((B, L), dtype=np.complex128)
        x[:, RAND + SYM:RAND + 2 * SYM] = _symbol_zeit(X)
        if h is not None:                                                   # Sendefilter, Laufzeit 16 ausgeglichen
            y = np.zeros_like(x)
            for k in range(len(h)):
                y[:, max(0, k - 16):L + min(0, k - 16)] += h[k] * x[:, max(0, 16 - k):L - max(0, k - 16)]
            x = y
        v = np.broadcast_to(np.asarray(s.get("versatz", 0), dtype=np.int64), (B,))
        for w in np.unique(v):
            sel = v == w
            x[sel] = np.roll(x[sel], int(w), axis=1)
        cfo = np.reshape(np.asarray(s.get("cfo_hz", 0.0), dtype=np.float64), (-1, 1))
        x *= np.exp(2j * np.pi * (cfo / FS * t[None, :] + rng.random((B, 1))))
        r += x
    n0 = 10 ** (-esn0_db / 10.0)
    r += np.sqrt(n0 * NFFT / float(NT) / 2) * (rng.standard_normal(r.shape) + 1j * rng.standard_normal(r.shape))
    a = RAND + SYM + CP - RUECK
    Y = (np.fft.fft(r[:, a:a + NFFT], axis=1) / SKAL)[:, BIN]
    en = np.abs(Y) ** 2 / n0
    n0_dach = rng.gamma(m, 1.0 / m, B) if m else np.ones(B)
    c = ton_schwelle(m, pfa) if m else -math.log(pfa)
    schw = c * n0_dach
    return en > schw[:, None], en, schw


def ton_verfehl_theorie(esn0_db, t_anz, m=M_RAUSCH, pfa=P_FA, n_g=200000, seed=1):
    """Verfehlrate eines Tons (T Töne eines Senders, ohne Ablage) aus der nichtzentralen χ²-Verteilung, gemittelt über
    die Rauschschätzung (nur zur Prüfung)"""
    from scipy.stats import ncx2
    lam = 2.0 * NT / t_anz * 10 ** (esn0_db / 10.0)
    c = ton_schwelle(m, pfa)
    g = np.random.default_rng(seed).gamma(m, 1.0 / m, n_g)
    return float(np.mean(ncx2.cdf(2 * c * g, 2, lam)))


# ==================================================================================================== Neue Lage (C1.1)
# Einbauplan C (ng/fpga/einbau_plan_c.md) §0 Nr. 1, §1.2, §2.1 Nr. 5 und 8, §2.3; Rechenvorschrift im Kopf unter
# „Neue Lage“. Die alte Lage (LAGE, FORMATE, KANDIDATEN, strom, empfang_*, blindsuche) bleibt unverändert.
LAGE_C = (-2, -1, 1)                              # SE0 = DL 0, SE1 = DL 1, SREF = DL 2, SE2 = DL 3 (Symbole ab der SREF)
ZEILE_C = (0, 1, 2)                               # Pilotzeile PIL[ZEILE_C[s]] des SE s (slot-Feld, §2.1 Nr. 4)
AL_C = {"AL1": 1, "AL2": 2, "AL3": 3}             # Zahl der SE je Bündelung; E = 80·AL Sendebit
KANDIDATEN_C = (("AL1", (0,)), ("AL1", (1,)), ("AL1", (2,)), ("AL2", (0, 1)), ("AL3", (0, 1, 2)))
KLASSEN_C = {"K0": (0, 1, 2), "KU": (0, 1), "KT": (2,)}        # gehörte SE je Klasse (§1.2)
SKALA_FEST_C = 24.0                               # Q der Softbits u8 für „fest“ (wie SKALA_FEST, Teil Q der alten Lage)
SH_MAX_C = 2                                      # kleinstes Gewicht der Nachführung 2^−2 (wie der Datenschlitz)
PILOTEN_IMMER_C = True                            # Piloten der drei SE auch ohne Steuerwort senden (Kopf, Entscheidung)


def lesbar_c(klasse, kandidaten=KANDIDATEN_C):
    """Indizes der Kandidaten, die eine Klasse lesen kann (alle ihre SE gehört)"""
    return [c for c, (_, se) in enumerate(kandidaten) if set(se) <= set(KLASSEN_C[klasse])]


def strom_c(zellen, rng, belegt=None, piloten_immer=PILOTEN_IMMER_C):
    """zellen (B, 120) der drei SE (je 40, SE0 zuerst) → (Sendestrom (B, L), Beginn der SREF im Strom).
    Umgebung wie im Rahmen (einbau_plan_c §1.1): DL 63 leer | SE0 | SE1 | SREF | SE2 | REF von D0 | 13 Datensymbole von
    D0 (zufällig, QPSK) | leer. belegt (3,) oder (B, 3): SE mit Steuerwort (Vorgabe alle); ein unbelegtes SE trägt keine
    Datenzellen und mit piloten_immer = False auch keine Piloten (dann ist das Symbol leer)."""
    B = zellen.shape[0]
    bel = np.ones((B, 3), dtype=bool) if belegt is None else np.broadcast_to(np.asarray(belegt, dtype=bool), (B, 3))
    pr = 3                                                                  # 0 leer, 1 SE0, 2 SE1, 3 SREF, 4 SE2, 5 REF D0
    P = pr + 3 + 13 + 1
    X = np.zeros((B, P, NFFT), dtype=np.complex128)
    X[:, pr, BIN[GERADE_I]] = REF
    for s, d in enumerate(LAGE_C):
        sym = datensymbol(np.where(bel[:, s:s + 1], zellen[:, ND * s:ND * (s + 1)], 0), ZEILE_C[s])
        if not piloten_immer:
            sym[~bel[:, s]] = 0
        X[:, pr + d] = sym
    X[:, pr + 2, BIN[GERADE_I]] = REF
    for m in range(13):
        X[:, pr + 3 + m] = datensymbol(qpsk(rng.integers(0, 2, (B, 2 * ND))), m)
    x = _symbol_zeit(X)
    x = np.concatenate([np.zeros((B, RAND)), x, np.zeros((B, RAND))], axis=1)
    return x, RAND + pr * SYM


def empfang_bekannt_c(r, n_ref, Hk, esn0_db):
    """Fassung „bekannt“ der neuen Lage: wahrer Kanal und wahres N0, keine Korrektur → Softwerte (B, 240)"""
    Y = np.empty((r.shape[0], 3, NT), dtype=np.complex128)
    for s, d in enumerate(LAGE_C):
        a = n_ref + SYM * d + CP - RUECK
        Y[:, s] = (np.fft.fft(r[:, a:a + NFFT], axis=1) / SKAL)[:, BIN]
    n0 = np.full(r.shape[0], 10 ** (-esn0_db / 10.0))
    return _llr(Y, Hk, np.ones((r.shape[0], 3), dtype=np.complex128), n0)


def pilotsummen_c(Y, H):
    """Y (B, 3, 44), H (B, 44) → zp (B, 3) = Σ_p PIL[ZEILE_C[s], p]·Y_s,p·conj(H_p) / Σ_p |H_p|², Σ_p |H_p|² (B,)"""
    Hp = H[:, PILOT_I]
    ph = np.maximum((np.abs(Hp) ** 2).sum(1), 1e-30)
    zp = (PIL[None, list(ZEILE_C), :] * Y[:, :, PILOT_I] * np.conj(Hp)[:, None, :]).sum(2) / ph[:, None]
    return zp, ph


def steigung_c(zp, maske):
    """Phasensteigung a (B,) in rad je Symbol aus den Pilotsummen der gehörten SE (maske) und der SREF als Stützstelle
    (Lage 0, Wert 1): a = arg Σ v_{k+1}·conj(v_k) über alle Paare benachbarter Lagen (Abstand 1) der Folge aus den
    gehörten Lagen und 0. K0: Paare (−2, −1), (−1, 0), (0, +1); KU: (−2, −1), (−1, 0); KT: (0, +1). Eindeutig bis ±π je
    Symbol (±1882 Hz)."""
    B = zp.shape[0]
    pkt = sorted([(LAGE_C[s], zp[:, s]) for s in maske] + [(0, np.ones(B, dtype=np.complex128))], key=lambda t: t[0])
    S = np.zeros(B, dtype=np.complex128)
    for (l0, v0), (l1, v1) in zip(pkt, pkt[1:]):
        if l1 - l0 == 1:
            S += v1 * np.conj(v0)
    return np.angle(S)


def korrektur_c(zp, v, maske, art, a):
    """Korrekturfaktor g (B, 3) je SE aus den Pilotsummen der gehörten SE mit den wahren Lagen LAGE_C.
    v (B,) Rauschvarianz eines zp = n0/Σ|H_p|²; art "wiener" | "dreh" | "keine" | "gerade" | "mittel" oder (B,) Feld
    davon; a (B,) Steigung aus steigung_c (nur für "dreh"). Kopf, „Neue Lage“."""
    B = zp.shape[0]
    pos = np.array(LAGE_C, dtype=np.float64)
    idx = list(maske)
    N = len(idx)
    nh = pos[idx]
    nq = nh.mean()
    dn = pos - nq                                                           # Abstand zum Schwerpunkt der gehörten SE
    s2 = float(((nh - nq) ** 2).sum())
    s2 = s2 if s2 > 0 else 1.0                                              # ein SE (KT): g1 = 0, nur gegen Teilen durch 0
    z = zp[:, idx]
    g0 = z.mean(1)
    g1 = (z * (nh - nq)[None, :]).sum(1) / s2

    def eine(k):
        if k == "keine":
            return np.ones((B, 3), dtype=np.complex128)
        if k == "mittel":
            return np.repeat(g0[:, None], 3, axis=1)
        if k == "gerade":
            return g0[:, None] + g1[:, None] * dn[None, :]
        if k.startswith("wiener"):
            t0_, t1_ = (TAU0, TAU1) if k == "wiener" else (float(x) for x in k.split(":")[1:])
            w0 = t0_ / (t0_ + v / N)
            w1 = t1_ / (t1_ + v / s2)
            return 1 + (w0 * (g0 - 1))[:, None] + (w1 * g1)[:, None] * dn[None, :]
        if k == "dreh":
            d = np.exp(1j * a[:, None] * dn[None, :])
            return d * (z * np.conj(d[:, idx])).mean(1, keepdims=True)
        raise ValueError(k)
    if isinstance(art, str):
        return eine(art)
    art = np.asarray(art)
    g = np.empty((B, 3), dtype=np.complex128)
    for k in np.unique(art):
        sel = art == k
        g[sel] = eine(str(k))[sel]
    return g


def kontext_neu(B, vorwissen=True, cfo_vorwissen_hz=0.0):
    """Kontext mit Vorwissen der Ablage (n = 1, dtheta = Vorwissen) bzw. ohne (n = 0)"""
    ktx = sf.Kontext(B)
    if vorwissen:
        ktx.n[:] = 1
        ktx.dtheta[:] = sf.wrap(np.round(np.asarray(cfo_vorwissen_hz) / FS * 4294967296.0).astype(np.int64), 32)
    return ktx


def empfang_c(r, n_ref, maske, ktx=None, vorwissen=True, cfo_vorwissen_hz=0.0, korrektur=None, pegel_db=None):
    """Steuerbereich der neuen Lage, Fassung „geschätzt“: Festkomma-Abtaststrom, an der SREF schlitz_fest.empfange(bis =
    "R8", mitteln = 0) mit dem Kontext ktx (None: kontext_neu(vorwissen, cfo_vorwissen_hz)), Fenster −2, −1, +1 mit dem
    Δθ des Kontexts geladen (D1 wie empfang_geschaetzt), dann Gleitkomma: Pilotsummen, Steigung, Korrektur über die
    gehörten SE (maske), Softwerte. Korrektur je Block nach KORREKTUR_VORGABE: Kontext n ≥ 1 → "wiener", n = 0 → "dreh"
    (korrektur = eine Art für alle). → (Softwerte (B, 240) SE0 … SE2 je 80, nicht gehörte SE = 0; dict(Z, Y, H, n0,
    zp, a, g))"""
    B = r.shape[0]
    sr, si = sf.strom_aus_gleit(r, pegel_db=-6.0 if pegel_db is None else pegel_db)
    if ktx is None:
        ktx = kontext_neu(B, vorwissen, cfo_vorwissen_hz)
    Z = sf.empfange(sr, si, n_ref, 2, ktx, mitteln=0, sh_max=SH_MAX_C, bis="R8")
    yi, yq, e = sf.lade(sr, si, n_ref, list(LAGE_C), Z["dtheta"])
    Xr, Xi = sf.v_fft64(yi, yq)
    d = (sf.FEST.sh_y + e - Z["e"][:, :1])[:, :, None]
    Yr = sf.sat(sf.schieb(Xr[:, :, BIN], d), sf.FEST.w_y)
    Yi = sf.sat(sf.schieb(Xi[:, :, BIN], d), sf.FEST.w_y)
    Y = Yr.astype(np.float64) + 1j * Yi.astype(np.float64)
    H = Z["H_r"].astype(np.float64) + 1j * Z["H_i"].astype(np.float64)
    n0 = np.maximum(Z["nn"].astype(np.float64), 1.0) / float(len(UNGERADE_I))
    zp, ph = pilotsummen_c(Y, H)
    a = steigung_c(zp, maske)
    art = korrektur if korrektur is not None else np.where(ktx.n > 0, KORREKTUR_VORGABE[True], KORREKTUR_VORGABE[False])
    g = korrektur_c(zp, n0 / ph, maske, art, a)
    llr = _llr(Y, H, g, n0)
    for s in range(3):
        if s not in maske:
            llr[:, 80 * s:80 * (s + 1)] = 0.0
    return llr, dict(Z=Z, Y=Y, H=H, n0=n0, zp=zp, a=a, g=g, ktx_ein=ktx)


def kontext_c(ktx, info, sh_max=SH_MAX_C):
    """Kontext aus nach dem Steuerbereich (wie „Kontext aus“ des Datenschlitzes, schlitz_fest.py Kopf, ohne
    Kanalmittelung): a18 = wrap18(round(a·2^18/2π)); n' = verloren ? 0 : min(n + 1, 15);
    dtheta' = verloren ? 0 : wrap32(Δθ + rshr(a18·KF68, 10 + min(SHTAB[n], sh_max))); cf' = cf aus R3."""
    Z = info["Z"]
    B = len(ktx.n)
    k2 = sf.Kontext(B)
    sh = np.minimum(np.array(sf.SHTAB)[ktx.n], sh_max)
    a18 = sf.wrap(np.round(info["a"] * (1 << sf.W_PH) / (2 * np.pi)).astype(np.int64), sf.W_PH)
    verl = Z["verloren"]
    k2.n = np.where(verl, 0, np.minimum(ktx.n + 1, sf.KTX_N_MAX))
    k2.dtheta = np.where(verl, 0, sf.wrap(Z["dtheta"] + sf.rshr(a18 * sf.KF68, 10 + sh), 32))
    k2.cfr, k2.cfi = Z["cf_r"].copy(), Z["cf_i"].copy()
    return k2


def blindsuche_c(llr, kode, klasse, verfahren="fest", q=SKALA_FEST_C, kandidaten=KANDIDATEN_C):
    """Softwerte (B, 240) → Kennung (CRC XOR) und Inhalt (20 Nutzbit als Zahl) je Kandidat (B, C); nicht lesbare
    Kandidaten −1. Ausgewertet werden alle für die Klasse lesbaren Kandidaten (§2.1 Nr. 8)."""
    B = llr.shape[0]
    kenn = np.full((B, len(kandidaten)), -1, dtype=np.int64)
    inh = np.full((B, len(kandidaten)), -1, dtype=np.int64)
    for c in lesbar_c(klasse, kandidaten):
        fmt, se = kandidaten[c]
        dec = dekodiere(np.concatenate([llr[:, 80 * s:80 * (s + 1)] for s in se], axis=1), kode, 36, verfahren,
                        q=q if verfahren == "fest" else None)
        kenn[:, c] = kennung_aus(dec)
        inh[:, c] = zahl_von(dec[:, :20])
    return kenn, inh


def annahme_c(kenn, inh, ek, soll=None):
    """Annahmeregel (§2.1 Nr. 8): jedes Wort eines lesbaren Kandidaten mit CRC XOR ek = 0 gilt, inhaltsgleiche
    Doppeltreffer zählen einmal. ek (B,) oder Zahl. → Zahl der angenommenen Worte (B,); mit soll (B,) (Inhalt als Zahl)
    zusätzlich richtig (B,) bool und falsch (B,) = angenommene Worte mit anderem Inhalt."""
    ek = np.broadcast_to(np.asarray(ek, dtype=np.int64), (kenn.shape[0],))
    tr = kenn == ek[:, None]
    anz = np.zeros(kenn.shape[0], dtype=np.int64)
    for c in range(kenn.shape[1]):
        neu = tr[:, c].copy()
        for c2 in range(c):
            neu &= ~(tr[:, c2] & (inh[:, c2] == inh[:, c]))
        anz += neu
    if soll is None:
        return anz
    richtig = (tr & (inh == np.asarray(soll, dtype=np.int64)[:, None])).any(1)
    return anz, richtig, anz - richtig.astype(np.int64)


def selbsttest_c(rng, melde):
    """Prüfungen 10–13 der neuen Lage (Teil von selbsttest)"""
    print("10 Neue Lage rauscharm (30 dB): je Klasse alle lesbaren Kandidaten fehlerfrei (3 × AL1 und ein AL3-Wort, T2/T3,"
          " gleit/fest, bekannt / geschätzt / Ablage ±400 Hz unbekannt mit Versatz / Schwund 90 Hz / nachgeführt)")
    B = 40
    for kode in ("T2", "T3"):
        eks = rng.integers(1, 0xFFF0, (B, 3))
        nutz = rng.integers(0, 2, (B, 3, 20), dtype=np.uint8)
        worte = [steuerwort(nutz[:, s], eks[:, s]) for s in range(3)]
        z3 = np.concatenate([sende_bits(w, kode, 80) for w in worte], axis=1)
        zA = sende_bits(worte[0], kode, 240)
        for sendung, z in (("3×AL1", z3), ("AL3", zA)):
            x, nr = strom_c(z, rng)
            for fall, kw in (("bekannt", {}), ("geschätzt", {}), ("Ablage ±400 Hz unbekannt, Versatz −2…+1", dict(
                    cfo_hz=rng.choice([-400.0, 400.0], B), versatz=rng.integers(-2, 2, B))), ("Schwund 90 Hz", dict(
                    schwund_hz=90.0)), ("nachgeführt +150 Hz (Kontext n = 4, dtheta = 0)", dict(cfo_hz=150.0))):
                r, Hk = kanal(x, rng, 30.0, **kw)
                fehl, zahl = 0, 0
                for kl, mk in KLASSEN_C.items():
                    if fall == "bekannt":
                        llr = empfang_bekannt_c(r, nr, Hk, 30.0)
                    elif fall.startswith("nachg"):
                        ktx = sf.Kontext(B)
                        ktx.n[:] = 4                         # Kontext ohne Kenntnis der 150 Hz: nur die Korrektur trägt
                        llr, _ = empfang_c(r, nr, mk, ktx=ktx, pegel_db=0.0)
                    else:
                        llr, _ = empfang_c(r, nr, mk, vorwissen=not fall.startswith("Ablage"), pegel_db=0.0)
                    for c in lesbar_c(kl):
                        fmt, se = KANDIDATEN_C[c]
                        if sendung == "3×AL1" and fmt != "AL1":
                            continue
                        if sendung == "AL3" and se[0] != 0:
                            continue
                        soll = worte[se[0]] if sendung == "3×AL1" else worte[0]
                        l = np.concatenate([llr[:, 80 * s:80 * (s + 1)] for s in se], axis=1)
                        for verf in ("gleit", "fest"):
                            dec = dekodiere(l, kode, 36, verf, q=SKALA_FEST_C)
                            fehl += int((dec != soll).any(1).sum())
                            zahl += B
                melde("%s %s %s" % (kode, sendung, fall), fehl == 0 and zahl > 0, "Blockfehler %d von %d" % (fehl, zahl))

    print("11 Steigung und Nachführung: Vorzeichen und Maßstab von a, Kontext aus wie der Datenschlitz")
    B = 400
    z = sende_bits(steuerwort(rng.integers(0, 2, (B, 20), dtype=np.uint8), rng.integers(1, 0xFFF0, B)), "T2", 240)
    x, nr = strom_c(z, rng)
    soll_a = 2 * np.pi * 100.0 * SYM / FS
    for kl, mk in KLASSEN_C.items():
        r, _ = kanal(x, rng, 30.0, cfo_hz=100.0)
        llr, info = empfang_c(r, nr, mk, vorwissen=True, cfo_vorwissen_hz=0.0, pegel_db=0.0)
        am = float(np.mean(info["a"]))
        k2 = kontext_c(info["ktx_ein"], info)
        hz = sf.ablage_hz(k2.dtheta)
        melde("%s: 100 Hz Restablage → a = %.4f rad (Soll %.4f ± 2 %%), Kontext nach einem Schritt (Gewicht 1/2) %.1f Hz "
              "(Soll 50 ± 3)" % (kl, am, soll_a, float(np.mean(hz))), abs(am / soll_a - 1) < 0.02 and abs(np.mean(hz) - 50) < 3)
    for kl, mk in KLASSEN_C.items():
        cfo = rng.uniform(-400.0, 400.0, B)
        ktx = sf.Kontext(B)
        for t in range(10):
            z = sende_bits(steuerwort(rng.integers(0, 2, (B, 20), dtype=np.uint8), rng.integers(1, 0xFFF0, B)), "T2", 240)
            x, nr = strom_c(z, rng)
            r, _ = kanal(x, rng, 10.0, cfo_hz=cfo)
            llr, info = empfang_c(r, nr, mk, ktx=ktx, pegel_db=0.0)
            ktx = kontext_c(ktx, info)
        rest = sf.ablage_hz(ktx.dtheta) - cfo
        rms = float(np.sqrt(np.mean(rest ** 2)))
        # Rechnung KT (ungünstigste Klasse): zp-Rauschen v = n0/4 = 0,025, Einzelmessung √(v/2) = 0,11 rad ≙ 67 Hz,
        # eingeschwungen mit Gewicht 1/4: 67·√(1/7) = 25 Hz; Soll höchstens 1,6-mal das
        melde("%s: Nachführung über 10 Unterrahmen bei +10 dB, Ablage ±400 Hz: Rest %.1f Hz eff. (Soll < 40, Rechnung KT "
              "25), n = 10 bei allen" % (kl, rms), rms < 40 and (ktx.n == 10).all())

    print("12 Blindsuche der neuen Lage rauscharm: Kandidaten je Klasse, Annahmeregel mit Doppeltreffern")
    B = 32
    for kode in ("T2", "T3"):
        eks = rng.integers(1, 0xFFF0, (B, 3))
        nutz = rng.integers(0, 2, (B, 3, 20), dtype=np.uint8)
        soll = np.stack([zahl_von(nutz[:, s]) for s in range(3)], axis=1)
        z = np.concatenate([sende_bits(steuerwort(nutz[:, s], eks[:, s]), kode, 80) for s in range(3)], axis=1)
        x, nr = strom_c(z, rng)
        r, _ = kanal(x, rng, 30.0)
        gut, txt = True, []
        for kl, mk in KLASSEN_C.items():
            llr, _ = empfang_c(r, nr, mk, pegel_db=0.0)
            kenn, inh = blindsuche_c(llr, kode, kl)
            for s in range(3):
                anz, ri, fa = annahme_c(kenn, inh, eks[:, s], soll[:, s])
                erwartet = s in mk
                gut &= bool((ri == erwartet).all() and (fa == 0).all() and (anz == int(erwartet)).all())
            txt.append("%s %d Kandidaten" % (kl, len(lesbar_c(kl))))
        nutz0 = nutz[:, 0]
        z = sende_bits(steuerwort(nutz0, eks[:, 0]), kode, 240)
        x, nr = strom_c(z, rng)
        r, _ = kanal(x, rng, 30.0)
        for kl, mk in KLASSEN_C.items():
            llr, _ = empfang_c(r, nr, mk, pegel_db=0.0)
            kenn, inh = blindsuche_c(llr, kode, kl)
            anz, ri, fa = annahme_c(kenn, inh, eks[:, 0], soll[:, 0])
            treffer = (kenn == eks[:, :1]).sum(1)
            if kl == "KT":
                gut &= bool((anz == 0).all())                               # AL3-Wort ohne SE0/SE1 nicht lesbar
            else:
                gut &= bool(ri.all() and (anz == 1).all() and (treffer == (3 if kl == "K0" else 2)).all())
        melde("%s: 3 × AL1 je Klasse nur die gehörten SE; ein AL3-Wort trifft über AL1 SE0, AL2 (und AL3) und zählt einmal"
              % kode, gut, "(%s)" % ", ".join(txt))

    print("13 Leerer Steuerbereich: ohne Piloten liefern die SE nur Rauschen (Steigung zufällig), mit Piloten nicht")
    B = 400
    for immer in (True, False):
        x, nr = strom_c(np.zeros((B, 120), dtype=np.complex128), rng, belegt=(False, False, False), piloten_immer=immer)
        r, _ = kanal(x, rng, 10.0, cfo_hz=50.0)
        _, info = empfang_c(r, nr, KLASSEN_C["K0"], pegel_db=0.0)
        rms = float(np.sqrt(np.mean((info["a"] / (2 * np.pi) * FS / SYM - 50.0) ** 2)))
        # mit Piloten: Einzelmessung K0, Rechnung ≈ 45 Hz (3 Paare, Rauschen je Paar v … 2v); ohne: gleichverteilt
        # in ±1882 Hz, Effektivwert 1087 Hz
        melde("Piloten %s: Steigung aus dem leeren Steuerbereich bei +10 dB, 50 Hz: Fehler %.0f Hz eff. (Soll %s)" % (
            "immer" if immer else "nur mit Steuerwort", rms, "< 60" if immer else "> 300"),
            (rms < 60) if immer else (rms > 300))


# ---------------------------------------------------------------------------------------------------- Prüfungen
def selbsttest():
    ok = True

    def melde(name, gut, text=""):
        nonlocal ok
        ok &= bool(gut)
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text))

    rng = np.random.default_rng(20261128)
    print("1  CRC gegen die Prüfwerte von „123456789“ (CRC-16/XMODEM 0x31C3, CRC-8/LTE 0xEA)")
    b = np.array([[int(c) for ch in b"123456789" for c in "{:08b}".format(ch)]], dtype=np.uint8)
    c16, c8 = int(zahl_von(crc(b, CRC16, 16))[0]), int(zahl_von(crc(b, CRC8, 8))[0])
    melde("CRC-16 0x%04X, CRC-8 0x%02X" % (c16, c8), c16 == 0x31C3 and c8 == 0xEA)
    nutz = rng.integers(0, 2, (500, 20), dtype=np.uint8)
    ek = rng.integers(1, 0xFFF0, 500)
    melde("Steuerwort: Kennung aus CRC zurückgewonnen (500 Worte)", (kennung_aus(steuerwort(nutz, ek)) == ek).all())

    print("2  Kodierer: Schreibweise der Generatoren und tail-biting")
    import conv27
    melde("T2 = Polynome von conv27/hnap_viterbi27", POLY["T2"] == (conv27.POLY_A, conv27.POLY_B))
    bits = rng.integers(0, 2, (300, 36), dtype=np.uint8)
    for kode in ("T3", "T2"):
        d = kodiere(bits, kode)
        # unmittelbar nach TS 36.212 §5.1.3.1: d_k^(i) = Σ_j g_i(j)·c_{(k − j) mod K}, g_i(0) = höchstwertige Stelle
        soll = np.zeros_like(d)
        for i, g in enumerate(KODES[kode]):
            for j in range(7):
                if (g >> (6 - j)) & 1:
                    soll[:, i] ^= np.roll(bits, j, axis=1)
        melde("%s gleich der Formel aus 36.212 (Ströme %d)" % (kode, d.shape[1]), (d == soll).all())
    v = conv27.kodiere(np.concatenate([bits[:, -6:], bits], axis=1)[:, :], False).reshape(300, -1, 2)[:, 6:42]
    melde("T2 tail-biting = conv27.kodiere mit vorangestellten letzten 6 Bits", (v.transpose(0, 2, 1) == kodiere(bits, "T2")).all())

    print("3  Ratenanpassung")
    for kode in ("T3", "T2"):
        n = len(POLY[kode])
        for K in (36, 64, 34):
            idx80 = rm_index(n, K, 80)[0]
            idxg = rm_index(n, K, 720)[0]
            voll = len(np.unique(rm_index(n, K, n * K)[0])) == n * K
            melde("%s K=%d: alle %d Kodebits einmal bei E = %d, Anfang verschachtelt" % (kode, K, n * K, n * K),
                  voll and (idxg[:80] == idx80).all())
    w = anpassen(kodiere(bits, "T3"), 320)
    melde("AL4-Wort beginnt mit dem AL2- und dem AL1-Wort", (w[:, :160] == anpassen(kodiere(bits, "T3"), 160)).all()
          and (w[:, :80] == anpassen(kodiere(bits, "T3"), 80)).all())
    z = zurueck(np.ones((1, 320), dtype=np.float32), 3, 36)
    melde("Rückgewinnung zählt die Wiederholungen (T3, AL4: 2–3 je Bit)", z.min() == 2 and z.max() == 3 and z.sum() == 320)

    print("4  Dekoder rauschfrei (alle Formate, beide Kodes, gleit/fest/ML)")
    for fmt in FORMATE:
        K = FORMATE[fmt][0]
        for kode in ("T3", "T2"):
            bb = rng.integers(0, 2, (64, K), dtype=np.uint8)
            llr = 4.0 * (1.0 - 2.0 * anpassen(kodiere(bb, kode), E_von(fmt)).astype(np.float32))
            g = (dekodiere(llr, kode, K) == bb).all()
            f = (dekodiere(llr, kode, K, "fest", q=SKALA_FEST[fmt]) == bb).all()
            m_ = (dekodiere(llr[:8], kode, K, "ml") == bb[:8]).all()
            melde("%s %s" % (fmt, kode), g and f and m_)

    print("5  „fest“ für T2 bitgleich zu fpga/model/hnap_fxp/viterbi.decode_batch (zyklische Softbits, U = 3 und 6)")
    from hnap_fxp import viterbi as fx_vit
    B = 3000
    for es in (-4.0, 0.0, 3.0):
        bb = rng.integers(0, 2, (B, 36), dtype=np.uint8)
        e = anpassen(kodiere(bb, "T2"), 160)
        llr = (2 * np.sqrt(2.0) * 10 ** (es / 10)) * ((1 - 2.0 * e) / np.sqrt(2) + rng.standard_normal(e.shape) * np.sqrt(0.5 * 10 ** (-es / 10)))
        sb = softbits_fest(zurueck(llr.astype(np.float32), 2, 36), SKALA_FEST["AL2"])
        for U in (3, UMLAEUFE_FEST):
            meins = viterbi_fest(sb, "T2", U=U)
            T = 8 * (-(-(U * 36 - 6) // 8)) + 6
            voll = np.empty((B, 2 * T), dtype=np.uint8)
            for t in range(T):
                voll[:, 2 * t] = sb[:, 0, t % 36]
                voll[:, 2 * t + 1] = sb[:, 1, t % 36]
            by = fx_vit.decode_batch(voll, (T - 6) // 8)
            t0 = ((U - 1) * 36) // 2
            ref = ((by[:, :, None] >> np.arange(7, -1, -1)[None, None, :]) & 1).reshape(B, -1)[:, t0:t0 + 36]
            ref = ref[:, (np.arange(36) - t0) % 36]                         # Schritt t0 + j trägt Nutzbit (t0 + j) mod 36
            melde("Es/N0 %+.0f dB, AL2, U = %d (%d Schritte), %d Blöcke" % (es, U, T, B), (ref == meins).all(),
                  "Blockfehler %d" % int((meins != bb).any(1).sum()))

    print("6  Umlauf U = %d gegen ML (verrauscht, 3000 Blöcke): gleiche Entscheidung in ≥ 99 %% und höchstens 1,35-mal"
          " die Blockfehler von ML (+5)" % UMLAEUFE)
    for kode, fmt, es in (("T3", "AL4", -4.5), ("T2", "AL1", 2.0)):
        bb = rng.integers(0, 2, (3000, 36), dtype=np.uint8)
        e = anpassen(kodiere(bb, kode), E_von(fmt))
        n0 = 10 ** (-es / 10)
        llr = (2 * np.sqrt(2.0) / n0) * ((1 - 2.0 * e) / np.sqrt(2) + rng.standard_normal(e.shape) * np.sqrt(n0 / 2))
        a = dekodiere(llr.astype(np.float32), kode, 36)
        mlr = dekodiere(llr.astype(np.float32), kode, 36, "ml")
        gleich = float((a == mlr).all(1).mean())
        fa, fm = int((a != bb).any(1).sum()), int((mlr != bb).any(1).sum())
        melde("%s %s %+.1f dB" % (kode, fmt, es), gleich >= 0.99 and fa <= 1.35 * fm + 5,
              "gleich %.2f %%, Blockfehler U=%d %d, ML %d" % (100 * gleich, UMLAEUFE, fa, fm))

    print("7  Empfang: Strecke rauscharm (30 dB) – alle Formate fehlerfrei; Softwerte bei „bekannt“ folgerichtig")
    for fmt in ("AL4", "SB", "RA"):
        art = FORMATE[fmt][1]
        K = FORMATE[fmt][0]
        for kode in ("T3", "T2"):
            B = 48
            nutz = zufall_nutz(rng, B, fmt)
            ek = rng.integers(1, 0xFFF0, B)
            bb = block_bits(nutz, fmt, ek)
            z = sende_bits(bb, kode, 80 * len(LAGE[art]))
            x, nr = strom(z, art, rng)
            for fall, kw in (("bekannt", {}), ("geschätzt", {}), ("unbekannte Ablage ±400 Hz, Versatz −2…+1", dict(
                    cfo_hz=rng.choice([-400.0, 400.0], B), versatz=rng.integers(-2, 2, B))), ("Schwund 90 Hz", dict(schwund_hz=90.0))):
                r, Hk = kanal(x, rng, 30.0, **kw)
                if fall == "bekannt":
                    llr = empfang_bekannt(r, nr, art, Hk, 30.0)
                else:
                    llr = empfang_geschaetzt(r, nr, art, vorwissen=not fall.startswith("unbek"), pegel_db=0.0)
                fehl = 0
                for f2 in ((fmt,) if art != "SE" else ("AL1", "AL2", "AL4")):
                    dec = dekodiere(llr[:, :E_von(f2)], kode, K)
                    fehl += int((dec != bb).any(1).sum())
                melde("%s %s %s" % (fmt if art != "SE" else "AL1/2/4", kode, fall), fehl == 0, "Blockfehler %d" % fehl)
    B = 4000
    bb = rng.integers(0, 2, (B, 36), dtype=np.uint8)
    e = anpassen(kodiere(bb, "T3"), 320)
    x, nr = strom(qpsk(e), "SE", rng)
    r, Hk = kanal(x, rng, -2.0)
    llr = empfang_bekannt(r, nr, "SE", Hk, -2.0)
    s = llr * (1 - 2.0 * e)
    melde("Softwerte „bekannt“ bei −2 dB: Mittel = Varianz/2 (Gauß-folgerichtig, ±3 %)",
          abs(s.mean() / (s.var() / 2) - 1) < 0.03, "Mittel %.3f, Varianz/2 %.3f, Soll 2·Es/N0 = %.3f" % (
              s.mean(), s.var() / 2, 2 * 10 ** -0.2))

    print("8  Blindsuche rauscharm: vier AL1-Worte an vier Kennungen, ein AL4-Wort (verschachtelte Kandidaten)")
    B = 32
    eks = rng.integers(1, 0xFFF0, (B, 4))
    nutz = rng.integers(0, 2, (B, 4, 20), dtype=np.uint8)
    for kode in ("T3", "T2"):
        z = np.concatenate([sende_bits(steuerwort(nutz[:, s], eks[:, s]), kode, 80) for s in range(4)], axis=1)
        x, nr = strom(z, "SE", rng)
        r, _ = kanal(x, rng, 30.0)
        llr = empfang_geschaetzt(r, nr, "SE", pegel_db=0.0)
        gut, txt = True, []
        for s in range(4):
            for verf in ("gleit", "fest"):
                gef, nb, welch, tr = blindsuche(llr, kode, eks[:, s], verf)
                gut &= gef.all() and (nb == nutz[:, s]).all() and (welch == s).all() and tr[:, s].all()
                txt.append(int(tr.sum()))
        z = sende_bits(steuerwort(nutz[:, 0], eks[:, 0]), kode, 320)
        x, nr = strom(z, "SE", rng)
        r, _ = kanal(x, rng, 30.0)
        gef, nb, welch, tr = blindsuche(empfang_geschaetzt(r, nr, "SE", pegel_db=0.0), kode, eks[:, 0])
        gut &= gef.all() and (nb == nutz[:, 0]).all() and (welch == 0).all() and (tr[:, [0, 4, 6]].all())
        melde("%s: jede Kennung findet ihr AL1-Wort zuerst in ihrem SE; AL4 auch über AL1 SE0 und AL2 {SE0, SE1}" % kode, gut,
              "(Treffer je Kennung und Dekoder über alle 7 Kandidaten: %s – AL2/AL4 über ein AL1-Wort tragen denselben Inhalt)"
              % txt)

    print("9  Tonsymbol: Fehlalarm im Rauschen und Verfehlrate gegen die χ²-Rechnung")
    B = 20000
    erk, _, _ = toene([], 0.0, B, rng)
    pfa = float(erk.mean())
    melde("Fehlalarm je Ton %.2e (Soll 1,00e-03 ± 15 %%, %d Töne)" % (pfa, erk.size), abs(pfa / P_FA - 1) < 0.15)
    for t_anz, es in ((1, -6.0), (5, 0.0)):
        tr = list(range(10, 10 + t_anz))
        erk, _, _ = toene([dict(traeger=tr)], es, B, rng, g33=False)
        mc = 1 - float(erk[:, tr].mean())
        th = ton_verfehl_theorie(es, t_anz)
        sd = math.sqrt(th * (1 - th) / (B * t_anz))
        melde("%d Ton/Töne, %+.0f dB: verfehlt %.4f, Rechnung %.4f (± 4σ = %.4f)" % (t_anz, es, mc, th, 4 * sd),
              abs(mc - th) < 4 * sd + 1e-4)
    erk, _, _ = toene([dict(traeger=[9], pegel_db=3.0, versatz=rng.integers(-2, 3, B)),
                       dict(traeger=[11], pegel_db=3.0, versatz=rng.integers(-2, 3, B))], 30.0, B, rng, g33=False)
    lk = float(erk[:, 10].mean())
    melde("leerer Ton zwischen zwei Sendern (+3 dB, Versatz ±2 in der Schutzzeit, ohne Ablage und G33) bei 30 dB: "
          "Fehlalarm %.2e (orthogonal, Soll 1e-3 ± 50 %%)" % lk, abs(lk / P_FA - 1) < 0.5)
    if "--nur-alt" not in sys.argv:
        selbsttest_c(rng, melde)
    print("STEUER_MODELL %s" % ("PASS" if ok else "FAIL"))
    return ok


def tabelle():
    for kode in ("T3", "T2"):
        n = len(POLY[kode])
        for fmt in FORMATE:
            K = FORMATE[fmt][0]
            idx = rm_index(n, K, E_von(fmt))[0]
            wdh = np.bincount(idx, minlength=n * K)
            print("%s %-3s K=%d E=%d: Kodebits gesendet %d von %d, Wiederholungen je Bit %d … %d; e_0 … e_15 = %s" % (
                kode, fmt, K, E_von(fmt), int((wdh > 0).sum()), n * K, wdh.min(), wdh.max(),
                ["d%d[%d]" % divmod(int(i), K) for i in idx[:16]]))
    print("Kandidaten: %s" % (KANDIDATEN,))
    print("Ton → Trägerindex: %s; Träger k: %s" % (TON_TRAEGER.tolist(), TRAEGER[TON_TRAEGER].tolist()))
    print("Tonschwelle c = %.3f (M = %d, P_FA = %g); Korrektur %s; Umläufe %d; Q %s" % (
        ton_schwelle(), M_RAUSCH, P_FA, KORREKTUR_VORGABE, UMLAEUFE, SKALA_FEST))
    print("Neue Lage: SE bei %s um die SREF, Pilotzeilen %s; Kandidaten %s; Klassen %s (lesbar: %s); Q %g; sh_max %d; "
          "Piloten immer %s" % (LAGE_C, ZEILE_C, KANDIDATEN_C, KLASSEN_C, {k: lesbar_c(k) for k in KLASSEN_C},
                                SKALA_FEST_C, SH_MAX_C, PILOTEN_IMMER_C))
    for kode in ("T2", "T3"):
        n = len(POLY[kode])
        for fmt, al in AL_C.items():
            idx = rm_index(n, 36, 80 * al)[0]
            wdh = np.bincount(idx, minlength=n * 36)
            print("%s %s E=%d: Ring %d, Kodebits gesendet %d, Wiederholungen je Bit %d … %d" % (
                kode, fmt, 80 * al, n * 36, int((wdh > 0).sum()), wdh.min(), wdh.max()))


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    elif "--tabelle" in sys.argv:
        tabelle()
    else:
        print(__doc__)
