# AP-54 – Hochlaufskript hnap_up.sh nach der erprobten TETRA-Folge B1–B12 (H1–H10), POSIX und mit busybox prüfbar – Abnahmeprotokoll

Stand nach der **Nachschärfung 2026-11-25** (Abnahmebefunde aus `scratch/korrektur/wf_umsetzung_ergebnis.json`,
Eintrag AP-54, `open_issues` 1–4; Einzelheiten `docs/abweichungen/ap54.md` §8).

Lauf `make -C tb/ap54 all` am 2026-11-25, Beginn 07:30:17, Dauer 122 s: **Exit 0**,
`HNAP_TB_RESULT ap54 PASS checks=739 failed=0 secs=122` (Protokoll `scratch/nachschaerfung_ap54/make_ap54.log`;
Einzelwerte `tb/ap54/build/protokoll.md`, `tb/ap54/build/summary.json`). Dieses Protokoll ist von Hand aus diesem Lauf
geschrieben; spätere Läufe überschreiben nur `build/`. Vor der Nachschärfung: 624 Prüfungen, PASS, 84 s
(`scratch/ap54/make_ap54.log`).

**Gesamtergebnis: alle Abnahmekriterien K1–K10 erfüllt, dazu die Nachschärfungsprüfungen K2T und K11.** Keine
bisherige Prüfung ist entfernt oder abgeschwächt; die vier Prüflücken der Abnahme sind geschlossen, die dort
überlebenden Mutanten X6, X7, X15, X16, X17 werden jetzt erkannt (Abschnitt 2.2).

Geprüfte Stände (`scratch/nachschaerfung_ap54/quellen_beim_lauf.sha256`): `sw/hnap_up.sh` 6c7d7fa4… (**unverändert**
seit der Umsetzung), `tb/ap54/run_ap54.py` 44c36d11…, `tb/ap54/treiber_attrappe.py` 21656948… (neu),
`tb/ap54/fifo_helfer.py` 8a45b905… (unverändert), `tb/ap54/Makefile` 811bea39… (nur Kommentar); das hnapctl aus AP-51
im Endstand: `sw/tools/hnapctl.c` 44d7c338…, `sw/tools/hnap_tools.c` 46ff1e0b…, `sw/pl_io_uio.c` 068c18c1….

Festlegungen und Abweichungen: `docs/abweichungen/ap54.md`. Produktdateien: keine geändert (`sw/hnap_up.sh` wie
geliefert, 398 Zeilen). Prüfdateien: `tb/ap54/{Makefile, run_ap54.py, fifo_helfer.py, treiber_attrappe.py, RESULT.md}`.

## 1. Läufe

| Lauf | Beginn | Dauer | Ergebnis |
|---|---|---|---|
| `make -C tb/ap54 all` (Nachschärfung, bewertet) | 2026-11-25 07:30:17 | 122 s | Exit 0, `PASS checks=739 failed=0` |
| Abnahme-Mutanten X6, X7, X15, X16, X17 je in einer Baumkopie (`scratch/nachschaerfung_ap54/abnahme_mutanten.py`, Ersetzungen wortgleich aus `scratch/abnahme_ap54/mutanten.py`; Kopie mit `sw/`, `tb/ap54/` ohne `build/`, `rtl/` als Verweis), je `make -C <kopie>/tb/ap54 all` | 2026-11-25 07:32–07:43, nach dem bewerteten Lauf; Kopien mit `run_ap54.py` 44c36d11… und `treiber_attrappe.py` 21656948…, danach wieder entfernt (`make.log` je Mutant bleibt) | je 119–141 s | alle 5 **erkannt** (make Exit 2), Tabelle 2.2 |
| `make -C tb/ap54 all` (Umsetzung, vor der Nachschärfung) | 2026-11-25 05:10:05 | 84 s | Exit 0, `PASS checks=624 failed=0` |

Kein AP-50-Lauf: K10 enthält die K12-Teilprüfung `sh -n` (Aufgabe 18), der volle AP-50-Lauf kommt im Gesamtlauf.
Kein schwerer Lauf, kein `flock` nötig; höchstens 4 Fälle gleichzeitig. `build/` belegt etwa 125 MB (dünn besetzte
2-GiB-Dateien für `HNAP_MEM`).

## 2. Abnahmekriterien

| Kriterium | Prüfung | Messwert | Ergebnis |
|---|---|---|---|
| K1 | `dash -n`, `busybox sh -n`, `bash -n`; erste Zeile; Textprüfung auf `iio_attr`, `devmem`, `--twice`, `date` (Teilzeichenkette), `cf_axi_adc` als Bind-Ziel, `unbind` auf `ad9361`, Umleitung nach `/sys`, `$IIO`, `$FPGA`, `$GPIO`, `$W` hinter einem `\|` (ohne `\|\|`, ohne Kommentare) | `-n` je Exit 0 ohne Ausgabe; erste Zeile `#!/bin/sh`; 0 Befunde. Gegenproben am Prüfer: 9 verbotene Muster alle gemeldet; 5 erlaubte Formen nicht gemeldet | **erfüllt** |
| K2 | 48 Gutläufe: Shell (dash, busybox sh, bash) × Rolle (bs, ue) × Treiber vorab gebunden ja/nein × `--vcxo 141` ja/nein × `--dac-sync` ja/nein (in den `--dac-sync`-Läufen zusätzlich `-t -45 -g 30`), je unter `strace`; Ereignisfolge gegen die von Hand aus `tetra_hochlauf.sh:216-239` und docs/11 §5 hergeleitete Sollfolge; Endzustand aus den Dateien; **neu in jedem Lauf:** kein Schreib-`openat` außerhalb von `$W`, Bind-Meldung nur bei gescheitertem Bind | 48/48 Exit 0, Ereignisfolge **gleich** der Sollfolge (Länge 78 vorab ohne VCXO, 135 vorab mit VCXO, 87 mit Binden ohne VCXO, 144 mit Binden und VCXO; je Shell identisch). Endzustand in allen 48: TX1 = `-60` bzw. `-45`, TX2 = `-89`, RX-LO/TX-LO je Rolle richtig, `filter_fir_config` = Inhalt von `AD9361_256kSPS.ftr`, 2 Ladevorgänge (Attrappe und strace). Zusätzlich je Shell: „Modul schon geladen“ (86), „alle Optionen“ (135), „Rate liest 2047999“ (78, FIFO) und **neu** „Bind scheitert beim Schreiben“ (`ad9361/bind` → `/dev/full`: `openat` gelingt, `write` endet mit ENOSPC wie am Gerät mit ENODEV; 87 Ereignisse, Bind-Ereignis mit `ok = falsch`, Exit 0, Meldung `H2: bind spi0.0 abgewiesen (F12: insmod bindet selbst)` genau einmal, danach `H2: gebunden`) und „Bind scheitert beim Öffnen“ (Modus 0444, ue mit `--vcxo 141`; 144 Ereignisse, ebenso) – 15/15 erfüllt. Dauer je Lauf 0,3–1,0 s | **erfüllt** |
| K2T (neu) | 24 Gutläufe mit dem **Rückleseformat des ad9361-Treibers** (`treiber_attrappe.py`): die Attribute `out_voltage0/1_hardwaregain`, `in_voltage0_hardwaregain`, `in_voltage_sampling_frequency` und beide LOs sind FIFOs; geschrieben `N` liest `N.000000 dB` (hardwaregain), Rate `N−1`, LO `N−2` – Format wörtlich nach TV2 `results/2026-10-15_erstkontakt/run_1/rohlog/board_protokoll.txt:777, 784, 789, 829-838` und `results/2026-10-18_g64_board/run_1/rohlog/board_protokoll.txt:5577-5611`. Shell × Rolle × (vorab \| Binden, wobei der Bind wie F12 scheitert) × (Vorgaben \| `--vcxo 141 --dac-sync -t -45 -g 30`) | 24/24 Exit 0, Ereignisfolge = Sollfolge, Werkzeugprotokoll = Soll. Je Lauf 14 Rücklesungen im Treiberformat angenommen (z. B. `-89.000000 dB`, `-60.000000 dB`, `40.000000 dB`, `2047999`, `434899998`, `439699998`), Protokoll der Attrappe je Attribut Schreibwerte = Sollwerte und je Schreiben genau ein Lesen; die 5 Rücklesungen mit Soll −89 lauten wörtlich `-89.000000 dB` wie am Board; Endzustand TX1/TX2/LOs richtig; in den Binden-Läufen Bind-Meldung genau einmal. Der Gutlauf endet also mit dem Treiberformat **nicht** mit Abbruch 7 | **erfüllt** |
| K3 | Werkzeugaufrufe in jedem Lauf (K2, K2T, K5, K7, K8, K11): Aufrufprotokoll der Attrappen = die `B`-Ereignisse der Sollfolge; strace: kein `execve` eines Systemwerkzeugs insmod, lsmod, udevadm, fuser, dmesg, sleep, kein busybox-Applet dieser Namen; Mutant M14 | 309 Läufe (63 K2 + 24 K2T + 210 K5 + 12 K11) mit Protokoll = Soll und 0 verbotenen `execve`; K7 und K8 prüfen dasselbe in ihren Läufen. M14 erkannt in allen 24 Läufen mit Binden, **auch unter busybox sh** (8/8) | **erfüllt** |
| K4 | VCXO: aus den Schreibvorgängen auf `gpio1011/1012/1013/value` Pegel nachführen, bei jeder steigenden CLK-Flanke mit CS = 0 DIN abtasten (unabhängig von der Sollfolge) | in allen 24 Matrixläufen mit `--vcxo 141` und den 3 Läufen „Bind scheitert beim Öffnen“: genau 1 Rahmen, 16 Flanken bei CS = 0, MSB zuerst `0x2340` = 141 << 6, CS vorher und nachher 1; „alle Optionen“ mit `--vcxo 0` → `0x0000` (3/3); 30/30 | **erfüllt** |
| K5 | 70 Abbruchfälle × 3 Shells = 210 Läufe unter strace. Erwartet: Exit-Kode; Ereignisfolge = Sollfolge bis einschließlich Fehlerpunkt, danach nur TX1 ← −89 und TX2 ← −89, wenn `ad9361-phy` zum Abbruchzeitpunkt existiert, sonst gar kein Schreibvorgang – **seit der Nachschärfung auch keiner außerhalb von `$W`**; keine Shellfehlermeldung | 210/210 erfüllt. Fälle wie bisher (Kodes 2–10, siehe `docs/abweichungen/ap54.md` §4.6) und **neu** `6_bind_scheitert_kein_geraet` (Bind → `/dev/full`, kein Gerät nach `settle` → Exit 6, kein Stumm-Schreibvorgang). Stummschalten aufgezeichnet in allen 62 Fällen mit Gerät (186 Läufe); in den 8 Fällen ohne Gerät (24 Läufe) kein Schreibvorgang nach dem Fehlerpunkt, weder unter `$W` noch außerhalb. Über **alle 348 Läufe** des gelieferten Skripts (K2, K2T, K5, K7 samt `stopp`, K8, K11): 0 Schreib-`openat` außerhalb von `$W` (ausgenommen `/dev/null` und die Terminalprobe `/dev/tty` von bash) | **erfüllt** |
| K6 | `pruefe` und `uhr` im Bibliotheksmodus in dash, busybox sh, bash; **neu:** Vergleichsart je `setze`-Attribut; `stumm` ohne Gerät unter strace | je Shell 20 `pruefe`-Fälle und 7 `uhr`-Fälle gleich dem Soll, Bibliotheksmodus allein gibt nur `ENDE` aus. **Vergleichsart:** `start -r bs -g 30 -t -45` und `start -r ue` mit `setze` als Aufzeichnung (lade, treiber, Messpunkte, vcxo leer): je 26 Aufrufe (Schritt, Attribut, Soll, Art) gleich dem Soll aus `tetra_hochlauf.sh:113-114, 167-168, 173-182, 236-237` und KORREKTURPLAN Aufgabe 8 – hardwaregain `dB` (H3, H4/H6 RX, H6, H10), Rate und LOs `freq`, `filter_fir_en` und RF-Bandbreiten `zahl`, Regelart/ensm/calib `text`; 6/6. **stumm ohne Gerät:** unter strace kein Ereignis und kein Schreib-`openat` außerhalb von `$W`, Rückgabe 0; 3/3. 13 Prüfungen | **erfüllt** |
| K7 | echtes `hnapctl`, nativ gebaut wie `sw/Makefile:64`; `HNAP_MEM` je Lauf eine dünn besetzte 2-GiB-Datei; Sollwerte der ADI-Register aus TV2 `07_PS_PL_CONTRACT.md:1967-1979` | Bau ohne Ausgabe; 11 Sollwerte gelesen. **start** bs/ue in 3 Shells: Exit 0, ADI-Werte = Soll, CTRL `0x00000001`, Folge = Soll. **stopp** im selben Baum: TX1 = TX2 = `-89`, CTRL `0x00000000`. **`0x7902005C` = 0x4**: Exit 10, TX1 = TX2 = `-89`, CTRL 0. Unterbefehle im Usage-Text. Jetzt zusätzlich in allen K7-Läufen kein Schreib-`openat` außerhalb von `$W`. 18/18 | **erfüllt** |
| K8 | `stopp` mit Attrappen, je Shell 7 Lagen + Aufruffehler | wie bisher (stumm, state, `rd ID`, `wr CTRL 0` je nach Lage; Exit 0; Aufruffehler Exit 2 und stumm), jetzt zusätzlich: kein Schreib-`openat` außerhalb von `$W` – insbesondere in der Lage „ohne Gerät“. 24/24 | **erfüllt** |
| K9 | 25 Mutanten an Kopien `build/mut/<id>/hnap_up.sh` (M1–M14 wie bisher, M15–M25 neu aus der Nachschärfung); Textstelle je genau einmal, `-n` in allen drei Shells; die zuständige Prüfgruppe läuft vollständig über alle drei Shells | alle 25 erkannt, Tabelle 2.1 | **erfüllt** |
| K10 | `rtl/` gegen `scratch/abnahme_konsol/sha_quellen_nach.txt`; `sh -n sw/hnap_up.sh`; `make -C tb/ap54 all` | 115/115 gleich; `sh -n` Exit 0; make Exit 0 | **erfüllt** |
| K11 (neu) | Messpunkte nie ein Abbruchgrund (KORREKTURPLAN Aufgabe 9) und Inhalt der Filter: je Shell 4 Läufe – dmesg-Attrappe mit den echten Zeilen nach dem Binden (EK `board_protokoll.txt:797-810`) plus 15 Prüfzeilen, die je genau ein Muster tragen | `inhalt`: M2-Block = `grep -E 'ad9361\|cf_axi\|SAMPL\|Tuning' \| tail -15` (docs/11:779) unabhängig in Python gebildet, 15 Zeilen; M3 H4/H6 = letzte 5 Zeilen (docs/11:804). `adi_dump_exit1`: `hnapctl adi-dump` endet mit 1 → `M2: hnapctl adi-dump Kode 1` und `M2b: … Kode 1` je genau einmal, Exit 0, Folge = Soll. `dmesg_exit1`: dmesg endet mit 1 und schreibt nur auf stderr → in M2/M3 nur diese Zeile, Exit 0. `beide_exit_binden` (ue, Binden): dmesg 1, adi-dump 3 → Exit 0, Kode 3 gemeldet, Filterinhalt richtig. 12/12, kein `ABBRUCH`, kein Schreibzugriff außerhalb `$W` | **erfüllt** |

### 2.1 Mutanten (K9)

| Mutant | Änderung | zuständig | gescheiterte Läufe (dash/busybox/bash) |
|---|---|---|---|
| M1 | ohne TX2-Dämpfung in H3 | K2 | K2 48 (16/16/16) |
| M2 | ohne Laden #2 | K2 | K2 48, K3 48 |
| M3 | FIR nach der Rate | K2 | K2 48 |
| M4 | `abbruch` ohne `stumm` | K5 | K5 186 von 210 (62/62/62; die 24 übrigen sind die Fälle ohne Gerät, dort ist kein Unterschied möglich) |
| M5 | exakte Frequenzprüfung | K2, „Rate liest 2047999“ | K2 3 (1/1/1), K3 3 |
| M6 | `pruefe` ohne Ziffernprüfung | K6 und K5 „Rate liest abc“ | K6 3, K5 3 |
| M7 | Neubinden trotz vorhandenem `ad9361-phy` | K2 | K2 24, K3 24 |
| M8 | VCXO-Bits LSB zuerst | K4 | K4 24 (8/8/8), K2 24 |
| M9 | Rahmen ohne `<<6` | K4 | K4 24, K2 24 |
| M10 | Gesundheitsgatter übersprungen | K2 | K2 48, K3 48 |
| M11 | TX1-Betriebspegel vor dem Gatter | K2 | K2 48 |
| M12 | M2 vor `daempfe H3` | K2 | K2 48 |
| M13 | ohne M2b | K2 | K2 48, K3 48 |
| M14 | `lsmod` statt `$LSMOD` | K3 (auch unter busybox) | K3 24 (8/8/8), K2 24 |
| M15 | `daempfe` mit Vergleichsart `text` statt `dB` (= Abnahme X6) | K2T und K6 | K2T 24 (8/8/8), K3 24, K6 6 (2/2/2) |
| M16 | H10 TX1 mit `zahl` statt `dB` | K2T und K6 | K2T 24, K3 24, K6 6 |
| M17 | RX-Verstärkung mit `text` statt `dB` | K2T und K6 | K2T 24, K3 24, K6 6 |
| M18 | Rate mit `zahl` statt `freq` | K2T und K6 | K2T 24, K3 24, K6 6 |
| M19 | TX-LO mit `zahl` statt `freq` | K2T und K6 | K2T 24, K3 24, K6 6 |
| M20 | Bind-Fehler führt zu Abbruch 6 (= X16) | K2 Bind-Fälle und K5 | K2 6 (2/2/2), K3 6, K4 3, K5 3 (`6_bind_scheitert_kein_geraet`: Exit 6 aus dem falschen Grund, Folge endet vor `settle`) |
| M21 | M2: `adi-dump`-Fehler führt zu Abbruch 7 (= X7) | K11 | K11 6 (2/2/2), K3 6 |
| M22 | M2b: `adi-dump`-Fehler führt zu Abbruch 7 | K11 | K11 6, K3 6 |
| M23 | M2-Muster ohne `Tuning` (= X15) | K11 | K11 9 (3/3/3) |
| M24 | M2 mit `tail -16` | K11 | K11 9 (3/3/3) |
| M25 | `stumm` ohne Prüfung auf `ad9361-phy` (= X17) | K5 (Fälle ohne Gerät), K8, K6 | K5 24 (8/8/8: alle 8 Fälle ohne Gerät), K8 3 („ohne Gerät“), K6 3 |

### 2.2 Abnahme-Mutanten gegen den nachgeschärften Prüfstand

Baumkopie je Mutant, Ersetzung wortgleich aus `scratch/abnahme_ap54/mutanten.py`, `make -C <kopie>/tb/ap54 all`
(Ergebnis `scratch/nachschaerfung_ap54/mutanten.log`, `mutanten_ergebnis.json`). In der Abnahme endeten alle fünf mit
`PASS checks=624 failed=0` (`scratch/abnahme_ap54/mutanten.log`).

| Abnahme-Mutant | jetzt | Fehlprüfungen |
|---|---|---|
| X6 `daempfe` mit `text` statt `dB` | make Exit 2, `FAIL checks=739` | K2T 25, K3 24, K6 6 (Vergleichsart), K9 1 |
| X7 M2-`adi-dump`-Fehler → Abbruch 7 | make Exit 2 | K11 6, K3 6, K9 1 |
| X15 M2-Muster ohne `Tuning` | make Exit 2 | K11 9, K9 1 |
| X16 Bind-Fehler → Abbruch 6 | make Exit 2 | K2 7, K2T 13, K3 21, K4 3, K5 4, K9 1 |
| X17 `stumm` ohne Geräteprüfung | make Exit 2 | K5 26, K6 3, K8 3, K9 1 |

(K9 1: der zugehörige Paketmutant findet im schon mutierten Skript seine Textstelle nicht mehr; das ist erwartet und
nicht die Erkennung.) Ergebniszeilen: X6 `FAIL checks=739 failed=56`, X7 `failed=13`, X15 `failed=10`, X16 `failed=49`,
X17 `failed=33`. Ein Vorlauf mit dem Prüfstand vor einer rein kosmetischen Änderung (Fehlernamen der K6-Vergleichsart)
ergab dieselben Zahlen (`mutanten_vorlauf.log`).

## 3. OFFEN

- Keine offenen Punkte im Code-Umfang von AP-54.
- Hinweis für die Schlusskonsolidierung (nicht Teil dieses Pakets): ARCH §9, §15 R13, §16.1 Nr. 3 und Nr. 21, D07 §5.5,
  §7.3, O11 und PLAN AP-60 sind nachzuziehen (`docs/abweichungen/ap54.md` Abschnitt 6).
- Abweichung T13 (`docs/abweichungen/ap54.md`): auch ein Aufruffehler (Kode 2) dämpft TX1/TX2, anders als
  TETRA `tetra_hochlauf.sh:252`. Das ist Absicht (01:862-863, K5), sollte aber in der Anleitung von AP-55 stehen.
- Die Kernel-Vergleichsquelle `K419` (`/home/kevin/Original/ADI/kernel/linux`, docs/11:26) liegt auf dieser Maschine
  nicht mehr vor (Suche nach `ad9361.c` über das ganze Dateisystem ohne Treffer). Das Rückleseformat der Attrappe ist
  deshalb nur aus den Board-Protokollen belegt; für die Attribute ohne Board-Beleg gilt Abschnitt 4.

## 4. Nur am Gerät

- vollständiger Lauf am LibreSDR: das **echte** ENODEV beim Bind (F12; das Verhalten „melden, weiter, Erfolg nur an
  `ad9361-phy`“ ist jetzt mit einem scheiternden Schreibvorgang geprüft), „Tuning RX/TX FAILED!“, Wartezeiten
  2 s / 0,5 s / 3 s (TETRA-Werte, 01_PLATFORM.md:2194-2195)
- Rücklesewerte von Rate und LOs bei 2,048 MS/s und 434,9/439,7 MHz (Rundung, R3, M3); die Attrappe benutzt die bei
  4,608 MS/s und 430/438 MHz gemessenen −1 Hz/−2 Hz
- ob der Treiber `in_voltage_rf_bandwidth` 1703632 bzw. `out_voltage_rf_bandwidth` 1701126 und
  `in_out_voltage_filter_fir_en` `1` genau zurückliest; TETRA belegt `zahl` nur für 200 kHz. Weicht ein Wert ab,
  endet der Lauf mit Abbruch 7, und das wird Befund M3
- Annahme von `AD9361_256kSPS.ftr` bei 2,048 MS/s durch den Board-Treiber (R4)
- ob die zwei Ladevorgänge nötig sind und was sie bewirken (O-01-1, Ursache offen)
- Wirkung des VCXO-Rahmens (M5)
- ob `in_voltage0_hardwaregain` im Modus `manual` den geschriebenen Wert zurückgibt (das Format `N.000000 dB` ist am
  Board belegt, der Wert nach `manual` nicht); ob `hnapctl gesund` am HNAP-Bitstrom besteht (`0x405C` Bit 0 ist bei
  TETRA nicht erprobt und könnte einen falschen Abbruch 10 auslösen, AP-51)
