# AP-01 – ROM- und Tabellengeneratoren: Protokoll

Stand: 2026-11-23. Aufruf: `make -C tb/ap01 all` (bzw. `tb/run_all.sh ap01`), Exit-Code 0.
Messwerte dieses Laufs: `tb/ap01/build/criteria.txt`, `build/check_roms.txt`, `build/neg.txt`, `build/mut_symtab.txt`,
`build/rom_sha256.txt`. Laufzeit etwa 3 Minuten (davon 1,5 Minuten Mutationstest der Symboltabelle).

**Nacharbeit nach der unabhängigen Abnahme** (6 Mängel, alle in der Testbench bzw. im Protokoll; die ROM-Dateien
und `tools/gen_roms.py` sind unverändert, `rtl/rom/` bytegleich): siehe §5.

**Ergebnis: alle Abnahmekriterien des PLAN (AP-01) erfüllt.**

Geliefert: `tools/gen_roms.py` → `rtl/rom/` (18 Dateien der PLAN-Liste, dazu `ilv_base.hex`, `pilot_pn.hex`,
`roms.meta`); `tb/ap01/{check_roms.py, mut_symtab.py, run_ap01.sh, gen_readmem_tb.py, Makefile}`; Formatfestlegungen in
`docs/abweichungen/ap01.md`. Kein RTL in diesem Paket, deshalb keine Lint-Stufe (die erzeugte Ladbarkeits-Testbench
läuft durch `iverilog -g2001 -Wall`).

Der Generator rechnet jede Tabelle selbst nach dem zitierten Quelltext; er liest keine Vektordatei.
`check_roms.py` importiert den Generator nicht, liest die `.hex`-Dateien von der Platte und vergleicht sie mit `REF/vectors`, `REF/liquid_dump`
und der ADI-`.coe`-Datei. Für Tabellen ohne Referenzdatei rechnet es auf einem anderen Weg nach (float64/numpy).

## 1. Abnahmekriterien des PLAN

| Kriterium (PLAN) | Messwert | Ergebnis |
|---|---|---|
| Interleaver: 0 Abweichungen | 32 208 Einträge verglichen (7 × `tables/intlv_perm_mcsN.txt` und 7 × `liquid_dump/il_perm_n.txt`), 0 Abweichungen; Länge 16 104; jede MCS-Tabelle ist eine Bijektion. Richtung `out[tab[i]] = in[i]` auf `s2 → s3` von `dl_mcs0…6`, `dl_mix`, `ul_mix`: 171 Datensätze, 389 528 Bits, 0 Abweichungen (Gegenrichtung: 166 800 Abweichungen) | erfüllt |
| Konstellationsindizes: 0 Abweichungen | 340 Punkte / 680 Komponenten gegen `tables/const_*.txt` (identisch mit `liquid_dump/const_*.txt`): 0 Pegel-/Indexabweichungen; alle 680 Werte gleich `round(float32-Tabellenwert·g_data·8196·64)` (geht jetzt hart in K2 ein: 680 von 680); größter Abstand zum ungerundeten Wert 0,456 LSB | erfüllt |
| Nachbartabellen: 0 Abweichungen | 1344 Einträge gegen `liquid_dump/softtab_{16,64,256}.txt`, 0 Abweichungen; Symbol 0 kommt in der 256-QAM-Tabelle 0-mal vor | erfüllt |
| S0/S1-Vorzeichen: 0 Abweichungen | 256 Vergleiche (`tables/S0_freq.txt`, `S1_freq.txt`, `liquid_dump/s0_s1.txt`), 0 Abweichungen; `M_S0` = 20, `M_S1` = 40 | erfüllt |
| Pilot-PN: 0 Abweichungen | m-Sequenz des Prüfskripts (dort selbst gebildet, kein Generator-Import) gegen `tables/pilot_pn.txt`: 510 Bits, 0 Abweichungen; `pilot_pn.hex` gegen `tables/pilot_pn.txt`, gegen die m-Sequenz des Prüfskripts und gegen `liquid_dump/pilot_ms8.txt`: je 0 | erfüllt |
| Symboltabelle: 0 Abweichungen | **K6a** `pilot`-Bit gegen `pilot_symbols_tx/rx` in `dl_mix`, `ul_mix`, `ul_rach/cfg.txt`: 744 Vergleiche, 0 Abweichungen, 24 ausgenommen (3 Sätze × 8 Stellen). **K6b** `type`/`pn_reset`/`pilot` gegen die `s6_ifft_in.txt`-Kopfzeilen der drei Sätze: 1886 Symbole, 0 Abweichungen; das `pilot`-Bit ist an allen 8 Ausnahmestellen gegen `s6` geprüft (DL-SF0 59/60/61/62 je 2×, UL-SF0 50/51/52/53 je 1×; Präambel-Kopfzeile `S0a/S0b/S1` ⇒ `pilot` = 0, Kopfzeile `pilot` ⇒ 1); Trägerbelegung der `s6`-Daten an 1884 Symbolen (Daten nur auf DATA/Steuertypen, Steuertypen immer belegt, Nullträger 0). **K6d** (neu) `slot`/`first_of_slot`/`last_of_slot`/`type` gegen die Abbildung `s4_modsym → s5_map_freq`: 143 Kanal-Datensätze, 61 489 Zellen, 0 Abweichungen; im DL zusätzlich jedes Symbol mit belegten Datenträgern einem abgebildeten Kanal zugeordnet. **K6c** vollständige Soll-Tabelle (alle 12 bit aller 256 Worte): 0 abweichende Worte; DL-SF0 = DL und UL-SF0 = UL außerhalb 49…62: 0 Abweichungen; DL-Slots je 512 Plätze, UL-Slots je 504, DLCTRL 64. **M** alle 3072 Einzelbit-Verfälschungen der Tabelle: 0 unerkannt | erfüllt |
| FIR: 0 Abweichungen | 129 Koeffizienten gegen `coefile_int.coe`, 0 Abweichungen; Summe 131 074; symmetrisch | erfüllt |
| Präambel-ROM exakt gleich den I16-Werten der Vektoren | `dl_mix`: 6 Datensätze, 816 I16-Werte, 0 Abweichungen; `ul_rach`: 3 Datensätze, 408 Werte, 0 Abweichungen. **Kein Befund, auch kein ±1 LSB.** Zusätzlich alle übrigen Sätze mit `s7_time_i16.txt`: 21 Datensätze, 2856 Werte, 0 Abweichungen | erfüllt |
| Skript deterministisch (zweiter Lauf bitgleiche `.hex`) | zwei Läufe: 21 Dateien, 0 nicht bytegleich; `rtl/rom/` gegen frische Erzeugung: 0 nicht bytegleich | erfüllt |
| Projektor: Polynom 4. Grades auf ≤ 1 LSB, max\|H\| ≈ 0,47 (Prüfung laut PLAN) | 2005 ganzzahlwertige Polynome 4. Grades, Amplitude bis 131 071 (voller s18-Bereich), Festkomma-Rechenweg mit den s18-Konstanten: größter Fehler 1 LSB; max\|H\| = 0,4698; Zeilenbetragssumme 2,452 | erfüllt |

Ausnahmeliste des `cfg.txt`-Vergleichs (Konstante in `check_roms.py`, PLAN [Review]):
`SYMTAB_CFG_EXCEPT_DL_SF0 = (59, 60, 61, 62)`, `SYMTAB_CFG_EXCEPT_UL_SF0 = (50, 51, 52, 53)`.

## 2. Zusätzliche Prüfungen (nicht im PLAN verlangt, im selben Lauf hart bewertet)

| Prüfung | Messwert |
|---|---|
| Vektoren unverändert | `sha256sum -c` 238 Dateien, rc = 0 |
| `sin1024.hex` | 1024 Werte gegen `32768·sin` (float64): größte Abweichung 0,496 LSB; 2 begrenzte Werte (±32 767 bei i = 256, 768) |
| `twiddle64.hex` | 64 Werte, größte Abweichung 0,459 LSB; k = 0 ist (65 536, 0) |
| `pilot_fit_w.hex` | w0 = 980…1120, w1 = −140…140, Nenner 8400; Momentbedingungen exakt, gegen numpy-Ausgleichsgerade 2,3e-13 |
| `s0_weight.hex` | 32 Werte gegen `s0[i]·conj(s0[i+32])·2^14` aus `tables/s0_time.txt`: größte Abweichung 0,464 LSB; Imaginärteil 0; Maximum 81 920 |
| Projektor-Aufbau | Synthese-Spalten exakt polynomial und paarweise orthogonal; Analyse-Mantissen = gerundeter exakter Wert; `S·A` gegen numpy-`pinv`: 1,4e-6 |
| Projektor, Zufallsdaten | 200 nicht polynomiale s18-Vektoren gegen `round(H·y)` (exakt in Brüchen): größter Fehler 1 LSB |
| Ladbarkeit | 20 Dateien / 19 262 Worte per `$readmemh` in Felder der deklarierten Größe geladen, mit `$writememh` zurückgeschrieben, wortgleich |
| `s0_weight.hex`, Rundung | 32 von 32 Werten gleich `round(float-Wert)` (geht jetzt hart in K11d ein) |
| Negativproben (N) | 41 Einzelwort-Verfälschungen (u. a. Präambel ±1 LSB, ein Interleaver-Eintrag, `pilot`-Bit an DL-SF0 59/60/61 und UL-SF0 50/51/52, first/last/slot/type in allen vier Symboltabellen): alle 41 führen zu Exit-Code ≠ 0 des zuständigen Kriteriums |
| Abdeckung der Negativproben (N2, maschinell gezählt) | 20 von 20 `.hex`-Dateien kommen in mindestens einer Negativprobe vor |
| Mutationstest Symboltabelle (M, `mut_symtab.py`) | 3072 Einzelbit-Verfälschungen, 0 unerkannt; 2203 erkennen schon die Vektor-Vergleiche K6a/K6b/K6d, 869 nur die Soll-Tabelle K6c (davon 512 reservierte Bits) – Aufschlüsselung je Feld in `build/mut_symtab.txt` |

## 3. Befunde

1. **Präambel:** Die in 200-bit-Arithmetik berechneten Werte treffen nach `trunc(8196·x)` alle 408 I16-Werte der
   Referenz. Der knappste Wert liegt 0,0027 LSB von einer Abschneidegrenze entfernt (gegen `tables/s0_time.txt`,
   `s1_time.txt` gemessen) – die float-Rechnung der Referenz ist dort auf derselben Seite geblieben. Die offene Frage
   „exakt oder ±1 LSB“ (PLAN §6) ist damit für das ROM beantwortet: exakt.
2. **Nachbartabellen:** eine exakte Ganzzahlrechnung der Abstände ergibt eine andere Tabelle als die Referenz
   (880 von 1344 Einträgen). Der Generator bildet deshalb die `float`-Rechnung von `modem_demodsoft_gentab` nach
   (Einzelheiten `docs/abweichungen/ap01.md` §6). Damit 0 Abweichungen.
3. **Projektor:** der erste Ansatz (orthonormale Basis, Analyse = Synthese in s18.17) erreichte das Kriterium nicht:
   4 LSB bei voller s18-Amplitude, unabhängig von der Breite der Zwischenwerte. Das Kriterium wurde nicht verändert,
   sondern das ROM-Format: Synthese = exakte ganzzahlige Orthogonalpolynome, Analyse = Mantissen mit Zeilenexponent
   (405 statt 400 Worte). Damit 1 LSB in einem Durchlauf, 0 LSB mit Nachprojektion des Rests
   (`docs/abweichungen/ap01.md` §4).
4. **Symboltabelle, UL-Schutzsymbole:** in `ul_mix` sendet die Referenz die Schutzsymbole 14, 48 und 63 zwischen zwei
   belegten Slots als Nullsymbol (`alloc = 1`, `type = nopilot`). Die Tabelle führt sie als `LEER`; der Vergleich
   bestätigt für alle 82 gesendeten Symbole vom Typ `LEER` ohne Pilot einen IFFT-Eingang von 0.

## 4. OFFEN

- **Abdeckung der Symboltabelle durch die Vektoren:** die `s6`-Kopfzeilen decken DL und DL-SF0 vollständig ab (64/64),
  UL aber nur 61/64 und UL-SF0 34/64 Plätze, weil 226 UL-Symbole in den Sätzen nicht gesendet werden
  (`zero`/`unwritten`). Die Abbildung `s4 → s5` (K6d) bestätigt alle Nutzlast-Plätze von DL, DL-SF0 und UL; in UL-SF0
  sendet kein Satz Slot 1 (15…28) und ULCTRL (30, 32) in Subframe 0/8 – diese 16 Plätze stehen als Konstante
  `SYMTAB_UL_SF0_UNMAPPED` im Prüfskript und sind nur über K6c („UL-SF0 = UL außerhalb 49…62“) geprüft.
  Insgesamt 869 von 3072 Einzelbits (512 reservierte, sonst `slot`/`first`/`last` an Plätzen ohne Nutzlast, Felder
  nicht gesendeter UL-Plätze) sind allein durch die Soll-Tabelle des Prüfskripts abgesichert, also gegen
  ARCH §5.1/§5.3 und die Festlegungen in `docs/abweichungen/ap01.md` §3, nicht gegen C-Vektoren. Das gilt insbesondere
  für die reinen Festlegungen dieses Pakets (`slot = 3` an DL-SF0 49…58, `slot = 0` auf LEER, first/last der
  `PTT_MARK`-Symbole 49/54), für die es in der Referenz kein Gegenstück gibt.
- **Bitlage und Typcodes der Symboltabelle, Wortformate aller ROMs** sind Festlegungen dieses Pakets
  (`docs/abweichungen/ap01.md` §2–§3); ARCH §5.3 nennt nur die Felder. In UL-SF0 trägt `pilot` auch an nicht
  gesendeten Stellen den Wert aus `gen_pilot_symbols` (49, 55, 57, 59, 61), weil der PLAN nur 50…53 vom
  `cfg.txt`-Vergleich ausnimmt – Nutzer müssen `type` mit auswerten.
- **`sin1024`, `twiddle64`, `s0_weight`, `pilot_fit_w`, `chest_proj`** haben keine Referenzdatei; geprüft ist die
  mathematische Richtigkeit, nicht die Eignung der Wortbreiten. Die legt das Golden-Model fest (AP-M1/M3). AP-M1 läuft
  parallel und könnte den Sinus anders runden (hier: ±1,0 auf ±32 767 begrenzt) – Model und RTL müssen dieselbe Datei
  benutzen.
- **Projektor, Format und Rechenweg:** `chest_proj.hex` hat 405 statt 400 Worte und ein anderes Format als
  ARCH §6.5 („Analyse 5 × 40, Synthese 40 × 5“): Analyse-Mantissen, ganzzahlige Synthese-Polynome, 5 Zeilenexponenten
  (`docs/abweichungen/ap01.md` §4). Der Nachweis ≤ 1 LSB gilt **nur** für den im Prüfskript definierten Rechenweg
  (`F = (1, 7, 9, 15, 18)`); er ist damit für AP-M3/AP-25 faktisch bindend – ein anderer Rechenweg braucht einen
  eigenen Nachweis. Ebenso weicht die Interleaver-Adressierung `ilv_base[mcs] + i` von ARCH §6.3
  `{mcs[2:0], i[11:0]}` ab (`ap01.md` §2). Beides muss von der ARCH-Pflege bzw. AP-12/AP-M3/AP-25 bestätigt werden.
- **Nachbartabellen auf ARM:** die Referenz-Dumps stammen aus dem x86-64-Build; ob `cabsf` der ARM-libm dieselbe
  Reihenfolge ergibt, ist nicht gemessen.

## 5. Nacharbeit nach der unabhängigen Abnahme

Alle Mängel wurden am Code nachvollzogen. `tools/gen_roms.py` und `rtl/rom/` sind unverändert (D2: 0 von 21 Dateien
nicht bytegleich); geändert wurden `check_roms.py`, `run_ap01.sh`, neu ist `mut_symtab.py`. Kein Kriterium wurde gelockert.

| Mangel | Befund am Code | Behebung | Nachweis |
|---|---|---|---|
| [major] `pilot`-Bit an DL-SF0 59/60/61, UL-SF0 50/51/52 ungeprüft | bestätigt: Solltyp wurde bei Präambeltypen nur aus `type` gebildet | K6b vergleicht das `pilot`-Bit jetzt an jedem gesendeten Symbol mit der `s6`-Kopfzeile (`S0a/S0b/S1` ⇒ 0, `pilot` ⇒ 1, `nopilot` ⇒ 0) und verlangt, dass alle 8 Ausnahmestellen so geprüft wurden | Negativproben Wort 123/124/125 und 242/243/244 xor 0x20: FAIL; Mutationstest `pilot`: 0 von 256 unerkannt, alle über Vektoren erkannt |
| [major] `type`/`slot`/`first`/`last` großflächig ungeprüft (994 von 3072 Flips) | bestätigt | (1) K6d neu: `s4 → s5`-Abbildung über die Tabellenfelder; (2) K6b: Trägerbelegung der `s6`-Daten für alle Typen; (3) K6c: vollständige Soll-Tabelle statt einzelner Regeln, einschließlich „SF0 = Normaltabelle außerhalb 49…62“ und überzähliger Bits | M: 0 von 3072 unerkannt. Generator-Mutationen der Abnahme (ROMs aus `scratch/abnahme_ap01/`, nur gelesen): m11 → K6d, K6c FAIL; m19 → K6c FAIL; m18 → K6d, K6c; m9/m10 → K6b, K6d, K6c |
| [minor] Negativproben trafen 17 von 20 Dateien | bestätigt, Aussage im Protokoll war falsch | Proben für `const_qam16.hex`, `const_qam64.hex`, `softtab_64.hex` ergänzt; die Abdeckung wird jetzt gezählt (N2) statt behauptet | N: 41 von 41 erkannt; N2: 20 von 20 Dateien |
| [minor] K5 importierte `gen_roms` | bestätigt | m-Sequenz steht im Prüfskript (nach `msequence.c:51,166-177`); `check_roms.py` importiert den Generator nicht mehr, `tools/` ist nicht mehr im Suchpfad | K5: 0 Abweichungen; m1 (Polynom im Generator) → K5 FAIL über `pilot_pn.hex` |
| [minor] K2/K11d: „identisch mit round(…)“ nur gedruckt | bestätigt | geht hart ein: K2 verlangt 680 von 680, K11d 32 von 32; die Toleranzgrenzen bleiben zusätzlich bestehen | K2, K11d PASS; m5 → K2 FAIL, m17 → K11d FAIL |
| [minor] `chest_proj.hex` 405 Worte, Rechenweg faktisch bindend; `ilv_base`-Adressierung | zutreffend, keine Änderung am ROM | im Protokoll (§4 OFFEN) und in `docs/abweichungen/ap01.md` §2/§4 als bindend bzw. bestätigungsbedürftig gekennzeichnet | K10 unverändert: 1 LSB, max\|H\| = 0,4698 |

Mutation m12 der Abnahme ist äquivalent (erzeugt bytegleiche ROMs) und bleibt deshalb zu Recht ohne Meldung.


## 6. Stufe 4: ROMs des Sendeformats `FMT_M1` (ARCH §17 W1 erledigt)

Stand: 2026-11-24 (Stufe-4-Konsolidierung). Lauf `make -C tb/ap01 all` im Gesamtlauf `tb/run_all.sh`: Exit-Code 0,
`AP-01: 0 nicht erfuellt` (`build/criteria.txt`).

**Änderung:** `tools/gen_roms.py` erzeugt zusätzlich fünf Dateien nach `rtl/rom/` (gleicher Algorithmus wie die
s18.6-/s18.16-Fassungen, mehr Nachkommabits):

| Datei | Wort | Inhalt |
|---|---|---|
| `const_{qpsk,qam16,qam64,qam256}_s20p8.hex` | 40 bit `{I[19:0], Q[19:0]}`, Tiefe 4/16/64/256 | `round(Pegel·α·g_data·8196·256)` (s20.8 in I16-Einheiten) |
| `twiddle64_tx_s20p18.hex` | 40 bit `{cos, sin}`, Tiefe 32 | `(cos, sin)(2πk/64)` s20.18, 1,0 = 262 144 |

**Nachweis „bitgleich zu den bisherigen Dateien“:** die Datenworte aller fünf Dateien (372 Worte) sind textlich
identisch mit `tb/apm1/rom_request/` (bisherige Quelle aller Verbraucher, von AP-M1 aus dem Golden-Model
geschrieben); die WIDTH/DEPTH-Kopfzeile ist gleich, verschieden sind nur die zwei Kommentarzeilen (Herkunft). Die
20 bisherigen Dateien in `rtl/rom/` sind vor und nach dem Generatorlauf bytegleich (D2 mit jetzt 26 Dateien;
Sicherung der alten Fassung: `scratch/stufe4/vorher/`).

**Neue Prüfungen (hart):**

| Kriterium | Messwert | Ergebnis |
|---|---|---|
| K12a Konstellationen s20.8 | 680 Komponenten gegen `tables/const_*.txt`: 0 Pegel-/Indexabweichungen, 0 Werte außerhalb 0,5 LSB, größte Abweichung 0,4115 LSB; gegen `model/hnap_fxp/tx.py` `FMT_M1.const_rom` (Ganzzahl-`isqrt`, anderer Rechenweg als der Generator): 0 Punkte verschieden | erfüllt |
| K12b Drehfaktoren s20.18 | 64 Werte gegen `262144·cos/sin` (float64): 0 Verstöße, größte Abweichung 0,4762 LSB; gegen `fft64.twiddle_table(18)`: 0 Worte verschieden; gegen `twiddle64.hex` (×4, ±2): 0 Verstöße | erfüllt |
| K12c Pilotwert | Model 331 751 = `round(8196·256/√40)` (float64) = `localparam PILOT` in `rtl/hnap_ofdm_tx.v` | erfüllt |
| K12d bitgleich zur Vorfassung | 5 Dateien, 372 Worte gegen `tb/apm1/rom_request/`: 0 verschieden, 0 WIDTH/DEPTH-Zeilen verschieden | erfüllt |
| N (erweitert) | 47 verfälschte Einzelworte (6 neue für K12, jede neue Datei mindestens eine), 0 nicht erkannt; N2: 25 von 25 `.hex`-Dateien abgedeckt | erfüllt |
| L (erweitert) | `$readmemh`/`$writememh`-Rundlauf über 25 Dateien, 19 634 Worte, 0 Abweichungen | erfüllt |

Umgestellte Verbraucher (lesen jetzt `rtl/rom/`): `board/scripts/build_hw.tcl`, `tb/ap14`, `tb/ap20`, `tb/ap21`,
`tb/ap22`, `tb/ap40`, `tb/ap50` (Einzelheiten ARCH §18.2). Die RTL-Vorgaben der Parameter sind unverändert (bloße
Dateinamen). `tb/apm1/rom_request/` wird von AP-M1 weiter geschrieben und dient nur noch als Vergleich (K12d).

## 7. Korrektur 2026-11-25 (Prüfbefund A2): K12d ohne bedingte Aufweichung

Die unabhängige Prüfung der Stufe-4-Konsolidierung (`scratch/korrektur/wf_pruefung_plan_ergebnis.json`, Befund A2) fand:
`check_roms.py` wertete K12d als `PASS info`, wenn `tb/apm1/rom_request/` fehlte – eine nicht dokumentierte, bedingte
Aufweichung des harten Kriteriums aus §6. Behoben in `tb/ap01/check_roms.py` (Docstring Zeilen 15–16 und K12d-Zweig
Zeilen 1001–1005): fehlt das Verzeichnis, ist K12d **nicht erfüllt (hart)**. Das Kriterium selbst ist unverändert.
Nachweis in Scheinbäumen (Symlinks auf `rtl/`, `model/`, `ref/`, Kopie von `check_roms.py`, Aufruf `--only K12`):
ohne `tb/apm1/rom_request/` → rc 1, `KRIT K12d FAIL hart`; mit → rc 0, `KRIT K12d PASS hart`; Gegenprobe mit der alten
Fassung ohne Verzeichnis → rc 0, `KRIT K12d PASS info` (Mitschriften `scratch/korrektur/schluss/a2/`). Danach
`make -C tb/ap01 all` (2026-11-25 13:42:52–13:48:31): Exit 0, `AP-01: 0 nicht erfuellt`, K12a–K12d `PASS hart`
(`build/check_roms.txt`). `tb/apm1/rom_request/` ist damit eine Pflicht-Vergleichsquelle und darf nicht gelöscht werden
(ARCH §3.1 [Korrektur]).

**Übernahme 2026-11-25.** Die Dokumentkonsolidierung, zu der diese Korrektur gehört, wurde um 14:07:33 von außen
abgebrochen und danach übernommen (ARCH §19.9). Dabei ist der Nachweis in Scheinbäumen wiederholt worden, mit gleichem
Ergebnis: ohne `tb/apm1/rom_request/` rc 1 und `KRIT K12d FAIL hart`, mit rc 0 und `KRIT K12d PASS hart`, alte Fassung
ohne Verzeichnis rc 0 und `KRIT K12d PASS info` (Mitschriften
`scratch/korrektur/schluss/uebernahme/a2_probe_{ohne,mit,alt}.log`). `make -C tb/ap01 all` ist erneut gefahren
(2026-11-25 15:37:46–15:41:04): Exit 0, `AP-01: 0 nicht erfuellt`, K12a–K12d `PASS hart`
(`scratch/korrektur/schluss/uebernahme/ap01_make.log`, `build/check_roms.txt`). Der Gesamtlauf nach der Korrektur
prüft ap01 in einer Baumkopie vom Stand 08:21, also mit `check_roms.py` vor dieser Korrektur (ARCH §19.8); die Fassung
mit hartem K12d belegen nur die beiden Läufe im Hauptbaum.
