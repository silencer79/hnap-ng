# AP-16 – Protokoll (`hnap_timebase`, `hnap_ptt`)

Stand: 2026-11-23. Aufruf: `make -C tb/ap16 all` (auch über `tb/run_all.sh ap16`), Laufzeit etwa 9 Minuten (davon
etwa 7 Minuten Mutationstest). Ergebnis des letzten Laufs: **Exit-Code 0**, 504 Einzelprüfungen, 0 fehlgeschlagen
(`build/checks.txt`, `build/criteria.txt`). Bewertet werden nur Exit-Codes, Berichtsdateien und Dateivergleiche.

## Gelieferte Dateien

| Datei | Inhalt |
|---|---|
| `rtl/hnap_timebase.v` | Grundzähler `M`/`t_abs` und vier Zeitlinien (tx, rx, PTT-Vorschau, Latch-Vorschau) mit `{frame, sf, sym, smp}`; BS/UE-Beziehungen, Epochenbefehl, Übernahme in den Sendezähler nur im sendefreien Symbol, Ereignisse (`*_sym_start`, `rx_sym_end`, `sf_tick`, `resync_arm`, `ra_window`, `smp_tick`), Strobe-Ausfall |
| `rtl/hnap_ptt.v` | PTT aus der angekündigten UL-Belegung mit Vor-/Nachlauf, Polarität, `force`/`src`, `COMPAT.ptt_gap`; liefert `tx_idle` an die Zeitbasis |
| `tb/ap16/tb_ap16.v` | Testbench: beide Module + `hnap_symtab`, Stimulusprogramm, Nachbildung der Ankündigung durch `hnap_tx_ctl`, Assertion „Sendesymbol = 68 Abtastwerte“, fünf Vergleichsströme |
| `tb/ap16/ap16_cmp.v` | Vergleicher wie `hnap_tb_cmp`, aber Verilator-tauglich (Sollwortzahl als Plusarg) |
| `tb/ap16/ap16_model.py` | Sollwerte: Ebene A (PTT-Folge direkt aus `ul_symbol_alloc.txt` bzw. `ul_rach`), Ebene B (Modell in ganzen Abtastwerten), Stimuli für 19 Szenarien |
| `tb/ap16/sim.sh`, `corrupt.py`, `mut_ap16.py`, `run_ap16.sh`, `Makefile` | ein Lauf, Negativproben, Mutationstest, Ablauf |
| `docs/abweichungen/ap16.md` | Schnittstellen, Festlegungen und Abweichungen gegenüber ARCH |

Fremde Dateien (`rtl/hnap_symtab.v`, `rtl/rom/*`, `tb/common/*`, `tools/*`) wurden nur gelesen.
`HNAP4PlutoSDR`: `git status --short` leer.

## Harte Abnahmekriterien (PLAN §3, AP-16)

Sollwerte: Ströme a…d je Abtastwert (alle Zählerstände, `t_abs`, Ereignisse, Sprünge, `ptt_o`, `tx_idle`) gegen das
Modell (Ebene B); Strom pa (PTT je Abtastwert der Sendezeitbasis) gegen die aus dem C-Vektor abgeleitete Folge
(Ebene A). Jeder Lauf mit 128 Takten fest und mit 390/391 Takten je Abtastwert; alle Zahlen gelten für beide.

| Nr. | Kriterium | Messwert | Ergebnis |
|---|---|---|---|
| K1 | Zähler über 3 Frames exakt (68/64/8) | Raster aus `cfg.txt` und `phy_config.h:36-49`: 68/64/8, Frame 34 816, Versatz 2 312. Lauf `bs3f` (BS): 104 584 Abtastwerte (3 Frames + 2 Symbole), 4 × 104 584 Worte, 0 Abweichungen; darin `t_abs`, tx/rx/pt/lt mit Frame-Nummer, alle Symbol- und Subframe-Ereignisse | **erfüllt** |
| K2 | BS: RX = TX − 2312 − Offset | `bs3f` (Offset 0), `bs3f9` (Offset 612 = 9 Symbole, 104 584 Abtastwerte), `bsoff` (27 292 Abtastwerte, 22 Wechsel von `RX_OFFSET_SMP`, u. a. 1, 67, 68, 69, 612, −1, −2311, −2312, −2313, 5000, 32 767, −32 768, Sprünge um genau ± 67 und ± 68): je 0 Abweichungen; das Modell prüft die Beziehung zusätzlich in jedem Abtastwert in ganzen Abtastwerten (modulo 65 536 Frames) | **erfüllt** |
| K3 | UE: Epoche setzt (0, 62, 0); TX = RX − 2312 + Offset + TA für TA 0…255 | Lauf `ueta`: 91 766 Abtastwerte, 0 Abweichungen. 10 Epochenbefehle übernommen (vergangen, zukünftig, ± 3, weit, an der Bereichsgrenze −65 535/+65 536), 2 außerhalb des Bereichs abgelehnt (`epoch_err`); in 91 745 Abtastwerten gilt rx = 62 Symbole + Abstand zur Epoche (mod Frame), der Abtastwert der Epoche selbst wurde als (0, 62, 0) durchlaufen. Beziehung TX − RX = −2312 + Offset + TA (Zählerstände) erfüllt für **alle 256 TA-Werte 0…255** bei `UL_OFFSET_SMP` = 37 und für 8 weitere Paare (Offset 0, −1, 100, 32 767, −32 768, −20, 612; TA bis 8 191): 264 von 264. Größerer TA = Sendezähler eilt vor (jeder TA-Schritt +1 erscheint als Sprung +1 der Sendezeitbasis) | **erfüllt** |
| K4 | TA-Wechsel **und** Epochenkorrektur wirken auf den Sendezähler nur im sendefreien Symbol; kein Sendesymbol ≠ 68 Abtastwerte (Assertion); Epochensprung ± 3 während eines laufenden UL-Slots | Läufe `uemix` (`lead` 68, `tail` 0) und `uemixc` (`lead` 100, `tail` 40, `ptt_gap` 1): je 174 080 Abtastwerte (40 Subframes, Belegung `ul_mix`), 0 Abweichungen. Von 7 Befehlen (Epoche +3, Epoche −3, TA 0→5, TA 5→200, Epoche −2, TA 198, `UL_OFFSET_SMP` −40) trafen 6 während eines laufenden Sendesymbols ein; die Sendezeitbasis sprang danach 7-mal (dazu einmal beim Anlauf), immer an einer Symbolgrenze bei `tx_idle`: −3 und +3 (die beiden Epochenkorrekturen, jede für sich), +5, +67/+67/+61 (TA-Schritt 195 in drei Schritten), −40. **2 040 gesendete Symbole, jedes genau 68 Abtastwerte `smp` 0…67 in Folge** (Assertion in der Testbench und im Modell; kein Sprung landete in einem Sendesymbol). Gegenprobe: mit abgeschalteter Sperre (`+force_idle=1`) schlagen beide Assertionen an (Exit-Code ≠ 0; „Sprung im Sendesymbol“ bzw. „Sendesymbol mit 71 Abtastwerten“) | **erfüllt** |
| K5 | ohne neue Epoche läuft die Sendezeitbasis frei weiter | längste Strecke ohne Änderung von Epoche und Versatz, in der tx und rx exakt weiterzählen: `ueta` 35 908, `uemix` 94 991, `uemixc` 94 923 Abtastwerte (> 1 Frame = 34 816; bei `uemix` 2,7 Frames mit laufender Belegung) | **erfüllt** |
| K6 | PTT deckt jedes `DATA`-Symbol aus `ul_symbol_alloc.txt` mit Vor-/Nachlauf, **keine** Lücke bei UL-Slot 1 + ULCTRL 0; mit `COMPAT.ptt_gap` Lücke wie Referenz | Ebene A, Fenster 16 Subframes = 1 024 Symbole = 69 632 Abtastwerte, PTT je Abtastwert, 0 Abweichungen in allen sechs Läufen. `ptt_gap` = 0 (`lead`/`tail` = 68/0, 0/0, 150/31): **856 von 856 `DATA`-Symbolen** samt Vor- und Nachlauf gedeckt, darunter Subframe 1 und 9, Symbol 30 (ULCTRL 0 nach Slot 1). `ptt_gap` = 1 (dieselben drei Einstellungen): 854 gedeckt, ungedeckt genau Subframe 1 und 9, Symbol 30; mit 68/0 ist die Folge **identisch zur Schaltfolge der Referenz** (ein ab `PTT_UP`-Symbol, aus ab `PTT_DOWN`-Symbol). Die Sollfolgen der beiden Modi unterscheiden sich in 272 Abtastwerten; fährt man den Standardmodus gegen das Soll des Kompatibilitätsmodus, meldet der Vergleich genau diese 272 | **erfüllt** |

## Regeln aus PLAN §1

| Nr. | Regel | Messwert | Ergebnis |
|---|---|---|---|
| K0 | Regel 7: Prüfsummen der Vektoren | `sha256sum -c` Exit-Code 0 | erfüllt |
| K7 | Regel 5: beide Strobe-Raster; Regel 6: Budget | alle 19 Szenarien mit 128 fest und 390/391: Mitschnitte bytegleich. `tb_stb` folgt `smp_stb` konstant nach 4 Takten. Hintergrundumrechnung: 11 Takte je Umrechnung, größter Abstand zweier Abschlüsse derselben Umrechnung 66 Takte (Grenze 93 für „Registeränderung wirkt zum nächsten Abtastwert“ bei 128 Takten), Epochenbefehl bis neuer Sollversatz höchstens 33 Takte. Kein FIFO im Paket | erfüllt |
| K8 | Regel 4: drei Werkzeugstufen | `hnap_timebase.v`, `hnap_ptt.v` (volles `-Wall`) und die Testbench (`--tb`): iverilog, verilator, xvlog je OK | erfüllt |
| K9 | Regel 3: Testbench erkennt Fehler | 13 Negativproben (je ein gekipptes Bit in den Strömen a, b, c, d, pa; gekürzte und verlängerte Solldatei; Soll des anderen PTT-Modus; Soll eines anderen Szenarios; fehlendes Pflichtargument): alle Exit-Code ≠ 0; die Bit-Proben melden genau einen Fehler am gekippten Wort | erfüllt |
| KI | 4-wertige Gegenprobe | iverilog, Szenarien `lost` (3 000 Abtastwerte) und `ivue` (6 000, UE mit Belegung, Epoche, TA, `force`/`src`/`pol`): 0 Abweichungen, Mitschnitt bytegleich zum Verilator-Lauf (kein X in den Ausgaben) | erfüllt |
| M | Mutationstest (nicht im PLAN) | 60 Mutationen des RTL (46 `hnap_timebase`, 14 `hnap_ptt`), 60 erkannt; das unveränderte RTL besteht dieselbe Laufliste. Drei weitere Kandidaten sind dem Original gleichwertig und stehen begründet in `mut_ap16.py` | erfüllt |

## Zusatz (nicht im PLAN verlangt)

- **Random Access** (`rachd`, `rachc`): PTT gegen `ul_rach` (Sendesymbole aus den Kopfzeilen von `s7_time_i16.txt`,
  PTT-Marken = die zwei nicht beschriebenen Symbole 49 und 54, `phy_ue.c:519-533`): 69 632 Abtastwerte, 0 Abweichungen,
  in beiden Modi ein ab Symbol 49, aus ab Symbol 54 (bei `lead` = 68).
- **Strobe-Ausfall** (`lost`, `lostue`): nach mehr als 4 096 Takten ohne `smp_stb` setzt `tb_lost`, der nächste Strobe
  startet `t_abs` und den Grundzähler bei 0 (`tb_restart`); 2 bzw. 1 Neustart, 0 Abweichungen.
- **Gekreuzte Rollen** (`x01`: `role_tx` = BS, `role_rx` = UE; `x10`: umgekehrt): je 9 000 Abtastwerte, 0 Abweichungen.
- **Synthese** (nur informativ, Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, 10 ns):
  `hnap_timebase` 1 054 LUT, 875 FF, WNS +1,41 ns; `hnap_ptt` 83 LUT, 36 FF, WNS +6,27 ns; 0 DSP, 0 BRAM, keine Latches.
  Das ist mehr, als ARCH §7 für die ganze Gruppe „Zeitbasis, Symboltabelle, PTT, `tx_ctl`, `slotctl`“ ansetzt
  (1 500 LUT) – siehe `docs/abweichungen/ap16.md` §5 Nr. 5.

## Einordnung der Sollwerte (ehrlich)

- **Ebene A** gibt es für dieses Paket nur für die PTT-Folge (`ul_symbol_alloc.txt`, `ul_rach`) und für die
  Rasterkonstanten. Die PTT-Sollfolge entsteht ohne das Modell des Moduls: Marken → Zustand → Abtastwerte.
- Die **Zählerstände** haben keinen C-Vektor (die Referenz zählt in Puffern, nicht in Abtastwerten). Sollwert ist
  `ap16_model.py` (Ebene B), vom selben Bearbeiter wie das RTL, aber in anderer Rechenweise (ganze Abtastwerte und
  `divmod` statt gemischter Zahlen und Dividierer); die Beziehungen aus ARCH §5.2 prüft das Modell in jedem Abtastwert
  zusätzlich direkt nach.
- „Sendesymbol“ ist in der Testbench, was `hnap_tx_ctl` (AP-22) später ankündigen wird: Belegung aus dem Vektor
  **und** Typ der Symboltabelle in {DATA, ULCTRL, S0A, S0B, S1, RA_REQ}. Die Schutzsymbole 14/48/63, die in
  `ul_symbol_alloc.txt` als `DATA` stehen (verkettete Slots, Nullsymbol), sind kein Sendesymbol, werden vom PTT aber
  gedeckt (in den 856 enthalten).
- Simulator: Verilator für alle Läufe, iverilog für zwei kurze (Begründung `docs/abweichungen/ap16.md` §5 Nr. 6).

## OFFEN

1. **`tx_quiet` und die Ankündigung `la_stb/la_on/la_ulctrl`** muss `hnap_tx_ctl` (AP-20/22) liefern; in der Testbench
   nachgebildet. Ohne `tx_quiet` (fest 0) werden große Differenzen in Schritten von 67 Abtastwerten abgebaut (geprüft),
   die erste Übernahme nach der Akquisition dauert dann bis zu 260 sendefreie Symbole.
2. **`tb_stb` statt `smp_stb`** als Abtasttakt aller Abnehmer der Zählerstände (4 Takte später) – beim Zusammenbau
   (AP-40) zu beachten, sonst liegt `t_abs` einen Abtastwert zurück.
3. **Epochenbefehl nur im Bereich ± 65 535 Abtastwerte** um den aktuellen Stand (sonst `epoch_err`).
4. **Kein sendefreies Fenster** (Dauerbelegung oder `lead + tail + 136` länger als die Lücke): Epoche/TA werden nicht in
   den Sendezähler übernommen, `tx_pend` bleibt 1. In `ul_mix` gibt es das Fenster in jedem Subframe außer denen mit
   ULCTRL 1 (Symbole 30…32 bzw. der freie Slot 1); ob die MAC im Betrieb Belegungen ohne Fenster erzeugt, ist nicht
   untersucht (in Subframe 0 ist Slot 1 immer frei, `mac_bs.c:489-491`).
5. **`ptt_gap`-Lücke „ULCTRL 0 + ULCTRL 1“ desselben UE** ist aus dem Code abgeleitet (`phy_ue.c:635-639`), in keinem
   Vektor enthalten und daher nur gegen das Modell geprüft, nicht gegen die Referenz.
6. **Betriebswerte** für `PTT.lead/tail`, `RX_OFFSET_SMP`, `UL_OFFSET_SMP` (ARCH §16 Nr. 6): nicht Teil von AP-16
   (AP-40/AP-61). Die PTT-Flanke ist auf die Sendezeitbasis bezogen; die Laufzeit durch `hnap_rate_tx` und den AD9361
   kommt am Gerät dazu und ist über `lead`/`tail` auszugleichen.
7. **Fläche** der Zeitbasis über der Schätzung von ARCH §7 (siehe oben); Timing nur aus der Synthese-Schätzung, nicht
   aus einem Implementierungslauf.
8. `hnap_symtab` hat zwei Nachschlage-Ports, gebraucht werden am Sender drei Zeitlinien (tx, pt, lt) – Sache von AP-22
   (`docs/abweichungen/ap16.md` §6).
