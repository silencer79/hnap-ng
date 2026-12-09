# 10 – HNAP: offizielle Dokumentation, Thesis und Projektstatus (Recherche)

Stand der Recherche: 2026-11-23. Netz war erreichbar (manual.hnap.de, hnap.de, github.com, api.github.com jeweils HTTP 200).

Zweck: Zusammenfassung dessen, was die HNAP-Autoren **dokumentiert** haben (Manual, Master-Thesis, Artikel, Vortrag, GitHub-Issues/-Releases), Abgleich gegen den lokalen Code und Ableitung der Punkte, die für eine FPGA-Portierung auf den LibreSDR (Zynq XC7Z020 + AD9361) zählen.

## 0. Kurzfassung

1. **manual.hnap.de ist ein reines Installations-/Bedienhandbuch** (10 Seiten, letzter Stand 2020-09-28). Es enthält **keine** PHY-/MAC-Spezifikation. Die eigentliche Protokolldefinition steht in der Master-Thesis von Lukas Ostendorf (RWTH Aachen / Rohde & Schwarz, 15.06.2020, 87 Seiten): Kapitel 3 „System Design“ plus Anhang A (PHY-Slots) und Anhang B (MAC-Nachrichten). Der Artikel sagt das ausdrücklich: Anhang + Kapitel „System Design“ „form the definition of the HAMNET Access Protocol“ [A S.4].
2. **Die Thesis ist keine bit-genaue Spezifikation.** Sie nennt weder Pilot-/Sync-Sequenzen, noch Interleaver, Scrambler-Maske, CRC-Polynome, Punktierungsmuster, Bit-Mapping oder Skalierungen. Diese Details existieren nur im Code (HNAP4PlutoSDR + Fork von liquid-dsp + libfec). **Für die HDL-Verifikation ist der C-Code die einzige Referenz.**
3. **Es gibt zwei on-air-inkompatible Stände.** Der lokale Checkout ist `master` (8c70b68) und entspricht funktional dem Release **v1.0.0** (einzige stabile Firmware). Der Zweig `develop` / Pre-Release **v2.0.0-rc1** ändert Pilot-Definition, Pilot-Lage im DL-Datenslot, DL-Sendeverhalten (BS schweigt im Leerlauf) und MAC-Header (ARQ). PR #20 nennt das wörtlich inkompatibel. `PROTO_VERSION` blieb dabei 0. **Vor dem HDL-Entwurf muss entschieden werden, gegen welchen Stand „on-air-kompatibel“ abgenommen wird.**
4. **Projektstatus: Laborstand, seit Februar 2021 inaktiv.** Keine dokumentierten Reichweitentests, keine PA-Tests, kein belegter Regelbetrieb. Offen sind laut Issues u. a. UL-AGC, UL-Resync, automatische Ratenanpassung, Mehr-BS-Betrieb.
5. **Die Autoren nennen FPGA-Auslagerung selbst als nächsten Schritt** (Viterbi in den Pluto-FPGA [T S.72]; „Making use of the FPGA to reduce load on the main CPU“ [A S.7]). Die CPU ist der begrenzende Faktor: MCS 5 läuft auf dem Pluto nicht stabil.

## 1. Quellenlage

Zitierweise in diesem Dokument:

| Kürzel | Quelle | Stand |
|---|---|---|
| `[M:<datei>:<zeile>]` | Manual-Quelltext, Repo `HAMNET-Access-Protocol/manual.hnap.de`, `docs/<datei>` | Commit 1ac3419 (2020-09-28), einziger Commit auf `master`/`develop` |
| `[T S.n]` | Master-Thesis, **PDF-Seite n** (gedruckte Seitenzahl = n − 7 im Hauptteil) | PDF erzeugt 2020-08-31 |
| `[A S.n]` | Artikel „HNAP4PlutoSDR – HAMNET on 70cm with the PlutoSDR“ (Jann Traschewski, DG8NGN), PDF-Seite n | veröffentlicht 2020-09-08 |
| `[P F.n]` | Vortragsfolien „HNAP – The HAMNET Access Protocol“, Folie n | 2020 |
| `[W:<datei>:<zeile>]` | Website-Quelltext, Repo `HAMNET-Access-Protocol/hnap.de`, `_i18n/en/<datei>` | Commit bff1306 (2020-09-08) |
| `#n` | Issue/PR im Repo `HAMNET-Access-Protocol/HNAP4PlutoSDR` | abgerufen 2026-11-23 |
| `src/...:zeile` | lokaler Code `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR`, Zweig `master`, Commit 8c70b68 | 2020-09-08 |

Lokale Kopien aller abgerufenen Quellen (zum Nachschlagen der Zeilen-/Seitenangaben):
`/home/kevin/claude-ralph/hnap/fpga/docs/sources_10_manual/`
- `manual.hnap.de/docs/*.md` – Manual-Quelltext
- `pdf/thesis.pdf`, `pdf/thesis_p.txt` (Text mit Marken `#### [PDF-Seite n]`), `pdf/pres*.{pdf,txt}`, `pdf/article_en*`, `pdf/artikel_de*`
- `hnap.de/about.md`, `hnap.de/history.md`, `hnap.de/_posts/`
- `github/issues_1.json` (alle 60 Issues/PRs), `github/releases.json`, `github/issues_relevant_with_comments.txt`

Abgerufene Seiten von manual.hnap.de (vollständige Sitemap, 10 URLs): `/`, `/prerequisites/`, `/installation/`, `/usage/`, `/system_config/`, `/advanced_config/`, `/building_the_fw/`, `/build_simulation/`, `/build_apps/`, `/documentation/callsign/`.

GitHub-Organisation `HAMNET-Access-Protocol`: 5 öffentliche Repos.

| Repo | Art | letzter Push | Inhalt |
|---|---|---|---|
| `HNAP4PlutoSDR` | Original | 2021-02-02 | Transceiver-Anwendung (LGPL-3.0), 31 Sterne, 26 offene Issues |
| `manual.hnap.de` | Original | 2020-09-28 | Manual (mkdocs, CC-BY-SA-4.0) |
| `hnap.de` | Original | 2022-12-11 | Website (Jekyll); nach 2020-09-08 nur Dependabot-PRs |
| `liquid-dsp` | Fork | 2020-06-03 | DSP-Bibliothek mit HNAP-Erweiterungen in `ofdmframesync`/`ofdmframegen` |
| `libfec` | Fork | 2020-06-03 | Viterbi mit ARM-NEON-Port |

Es gibt **kein** Wiki (bei den Original-Repos deaktiviert), **keinen** plutosdr-fw-Fork und **kein** HDL-Repo. Die Firmware entsteht aus dem unveränderten `analogdevicesinc/plutosdr-fw` plus RT-Kernel-Patch und rootfs-Overlay [M:building_the_fw.md:37-44,105-127]. Das Pluto-FPGA-Design bleibt also das ADI-Standarddesign.

Nicht ausgewertet (OFFEN): Video des SDRA-2020-Vortrags (YouTube `AMATF5XX71o`), Telegram-Gruppe und Groups.io-Liste (auf hnap.de verlinkt, nicht per Abruf lesbar). Zwei Websuchen nach späteren Betriebs-/PA-Berichten lieferten nichts außer der Projektankündigung auf der 44net-Mailingliste.

## 2. Systemkonzept

### 2.1 Frequenzen, Duplex, Bandbreite

| Größe | Wert | Beleg |
|---|---|---|
| Downlink (BS sendet) | 439,700 MHz | README.md:9; [T S.24]; `src/phy/phy_config.h:33` |
| Uplink (Nutzer senden) | 434,900 MHz | README.md:9; [T S.24]; `src/phy/phy_config.h:32` |
| Duplexabstand | 4,8 MHz (FDD) | [M:system_config.md:59-60]; [W:history.md:15-17] |
| Kanalbreite | 200 kHz je Richtung (±100 kHz) | [T S.24]; [W:history.md:161-165] |
| belegte Bandbreite | 40 × 4 kHz = 160 kHz | [T S.36]; [A S.2] |
| max. Strahlungsleistung BS | 15 W ERP (= 43,9 dBm EIRP) | [T S.24, S.31] |
| Sendeart im BNetzA-Antrag | F1D, 200 kHz, 11,76 dBW ERP | [W:history.md:236-246] |

Achtung, Fehler in den Folien: Folie 4 nennt „439,7 MHz UL / 434,9 MHz DL“ [P F.4]. Thesis, Artikel, Manual und Code sagen übereinstimmend das Gegenteil.

### 2.2 Topologie und Zellkonzept

- Stern: eine Basisstation (BS) als Koordinator, Clients (UE) kommunizieren nur über die BS [T S.25-26, S.43].
- **BS vollduplex** (sendet auf 439,7 und empfängt gleichzeitig auf 434,9), **Clients halbduplex ohne Duplexer** – ausdrückliche Kostenentscheidung [T S.27]; [M:prerequisites.md:22-23].
- Maximal **14 Clients** pro BS [T S.71]; [P F.8]; README.md:10. Im Code: 4-Bit-User-ID, `MAX_USER 16`, davon ID 0 = „unbenutzt“ und ID 1 = Broadcast (`src/mac/mac_config.h:36,54,56`).
- Zielszenario stationär; Doppler-Robustheit ausdrücklich begrenzt [T S.26].
- **Kein Mehrzellen-/Gleichkanalkonzept.** Alle BS senden dieselbe Sync-Sequenz; unterschiedliche m-Sequenzen je BS sind nur eine offene Idee (#7). Die Koordinierung setzt auf Richtantennen und Polarisation statt Schutzzonen [W:history.md:206-215].
- Rufzeichennennung: per LLDP alle 60 s über das TAP-Interface, also als Nutzdaten über die Luft [M:documentation/callsign.md:7-14]; `startup_scripts/S90transceiver.sh`. Keine Verschlüsselung (rechtliche Vorgabe) [A S.1].

### 2.3 Anforderungen aus der Thesis

- VoIP-fähig: Ende-zu-Ende ≤ 150 ms, davon 70 ms für die Netzschicht, Jitter ≤ 60 ms [T S.26].
- Spektralmaske ITU-R SM.1541 Annex 9: −10 dB ab 100 kHz Ablage, −43 dBc ab 240 kHz, −50 dBc ab 450 kHz (bei 15 W) [T S.25].
- Nebenaussendungen ITU-R SM.329-12 Kat. A: ≤ −55 dBc [T S.61].
- Ethernet-Transparenz (Schicht 2), IPv4 [T S.25, S.43].
- Skalierbarkeit auf andere Bandbreiten durch Ändern von FFT-Größe und Trägerbelegung [T S.27, S.71].

## 3. PHY laut Dokumentation

### 3.1 OFDM-Grundparameter

| Parameter | Wert | Beleg Doku | Beleg Code |
|---|---|---|---|
| Abtastrate Basisband | 256 kHz | [T S.46] | `src/phy/phy_config.h:38`, `config.txt:6` |
| FFT-Größe | 64 | [T S.36] | `src/phy/phy_config.h:36` |
| Trägerabstand | 4 kHz | [T S.36] | folgt aus 256 kHz / 64 |
| Cyclic Prefix | 4 Samples = 15,625 µs | [T S.36] | `src/phy/phy_config.h:37` |
| Abtastperiode Ts | 3,90625 µs | [T S.36] | – |
| OFDM-Symbol | 68 Samples = 265,625 µs | [T S.74] | `nfft+cp_len` |
| belegte Träger | 40 (32 Daten + 8 Piloten in Pilot-Symbolen) | [T S.36]; README.md:8 | `src/phy/phy_config.c:122-123` |
| Guard-Träger | 12 + 12 | [T S.37, Fig. 3.3]; [A S.2] | `src/phy/phy_config.c:104-115` |
| Taper/Fensterung | keine | nicht dokumentiert | `ofdmframegen_create(nfft, cp_len, 0, …)` `src/phy/phy_bs.c:52` |

Trägerbelegung im Detail (nur im Code, nicht in der Thesis):
- FFT-Bin-Index `i` (0 = DC, 1…31 = positive Frequenzen, 32…63 = negative). Belegt sind `i = 0…19` und `i = 44…63`, also **−20 … +19** (`src/phy/phy_config.c:108-115`). Das ist asymmetrisch und **der DC-Träger (Bin 0) trägt Daten.** Der Kommentar in `config.txt:16` bestätigt die Zählweise („Starting with DC carrier at position 0“).
- Piloten auf `i = 2, 7, 12, 17` und `i = 61, 56, 51, 46` (= −3, −8, −13, −18) (`src/phy/phy_config.c:118-121`); identisch mit `config.txt:21-24`.
- In fft-verschobener Zählung (Thesis Fig. 3.3, Artikel Fig. 1) sind das die Träger 12…51. Passt zusammen.

FPGA-relevant: Der AD9361 ist ein Direktmischer. Ein DC-Offset/LO-Durchschlag fällt genau auf einen Datenträger. Die Doku erwähnt das nicht; OFFEN, wie stark die AD9361-DC-Kalibrierung die BER auf Bin 0 beeinflusst.

### 3.2 Modulation und Kanalcodierung

MCS-Tabelle (Manual und Thesis stimmen in Modulation/Coderate überein):

| MCS | Modulation | Faltungscode | Datenrate laut Manual | UDP-Messung Thesis | Bemerkung |
|---|---|---|---|---|---|
| 0 | QPSK | K=7, r=1/2 | ~80 kbps | 86 kbps | Pflicht-MCS; auch für alle Steuer-Slots und Broadcast |
| 1 | QPSK | K=7, r=3/4 | ~120 kbps | 130 kbps | |
| 2 | 16-QAM | K=7, r=1/2 | ~180 kbps | 184 kbps | |
| 3 | 16-QAM | K=7, r=3/4 | ~280 kbps | 284 kbps | |
| 4 | 64-QAM | K=7, r=1/2 | ~280 kbps | 284 kbps | |
| 5 | 64-QAM | K=7, r=3/4 | „currently unstable. sometimes not working“ | 434 kbps | CPU-Grenze des Pluto |
| 6 | 256-QAM | K=7, r=1/2 | ~380 kbps | 380 kbps | |

Belege: [M:system_config.md:26-34]; [T S.35, Tab. 3.6]; [T S.68, Tab. 5.3]; Code `src/phy/phy_common.c:47-71` (liquid `LIQUID_MODEM_QPSK/QAM16/QAM64/QAM256`, `LIQUID_FEC_CONV_V27` bzw. `LIQUID_FEC_CONV_V27P34`).

Was die Doku zur Codierung sagt:
- Faltungscode K=7, Rate 1/2, höhere Raten durch Punktierung; Soft-Decision-Viterbi [T S.34].
- Interleaver gegen Burstfehler, ohne Angabe des Verfahrens [T S.34]. Die Thesis vermutet selbst, dass die Blocklänge zu klein ist [T S.57].
- Scrambling nur für den DL-Control-Slot erwähnt [T S.75].
- CRC: 16 Bit für Datenslots, 8 Bit für Steuer-Slots [T S.74-76].
- Viterbi: eigener ARM-NEON-Port des libfec-SSE2-Decoders, Faktor 2,8 schneller als portables C; die SIMD-Varianten verlieren 0,2 dB gegenüber portablem C wegen gröberer Metrik-Quantisierung [T S.67-68].

Was die Doku **nicht** sagt und nur im Code steht (Auswahl, als Einstieg für die Code-Analyse):
- Generatorpolynome, Punktierungsmatrix, Tail-Behandlung („16 bit for conv encoding“ in `src/phy/phy_common.c:124`).
- Interleaver: `interleaver_create(enc_size)` aus liquid, je MCS (`src/phy/phy_common.c:81-85`); nur auf Datenslots angewandt (`src/phy/phy_bs.c:203`), **nicht** auf Steuer-Slots (`src/phy/phy_bs.c:230-261`).
- Scrambler: liquid `scramble_data`, statische XOR-Maske 0xB4, 0x6A, 0x8B, 0xC5 zyklisch (`liquid-dsp/src/random/src/scramble.c:33-53`, `liquid-dsp/include/liquid.internal.h:1830-1833`). Angewandt auf DL-Control (`src/phy/phy_bs.c:243`) **und** Sync-Info (`src/phy/phy_bs.c:141`); nicht auf UL-Control, RA und Datenslots.
- CRC: `LIQUID_CRC_16` bzw. `LIQUID_CRC_8`, bei CRC16 High-Byte zuerst (`src/mac/mac_channels.c:117-122`).
- Bit→Symbol: `liquid_repack_bytes` + `modem_modulate` (`src/phy/phy_bs.c:207-216`).
- Symbol-Skalierung im Generator: `g_data = 1/sqrt(M_pilot + M_data)` (`liquid-dsp/src/multichannel/src/ofdmframegen.c:165`).

### 3.3 Piloten und Kanalschätzung

Dokumentiert:
- Zwei Symboltypen: mit Piloten (P) und ohne (D). In Datenslots trägt **jedes zweite OFDM-Symbol** Piloten; ursprünglich geplant war jedes zehnte, das funktionierte nicht [T S.36].
- Piloten sind BPSK-Töne [T S.71].
- Feine CFO-Nachführung über die Pilotphase: `dφ_corr = (φ_new − φ_old) / (t_p · N_fft)` mit `t_p = 2`, dann `dφ_new = dφ_old + α · dφ_corr` mit `α = 0,1` [T S.50, Gl. 4.1/4.2]. Im Code: Faktor 0,1 in `liquid-dsp/src/multichannel/src/ofdmframesync.c:1305`.
- Entzerrung: Phase und Betrag je Pilot schätzen, über die Datenträger interpolieren; Symbole ohne Piloten übernehmen die letzte Schätzung, keine Zeitinterpolation [T S.50, S.72].
- **Widerspruch in der Thesis:** S.50 nennt „second order polynomial filter“, S.72 nennt „linear interpolation“. OFFEN – per Code (`ofdmframesync.c`, Fork) zu klären.

Nur im Code:
- Pilotfolge aus `msequence_create_default(8)` (`ofdmframegen.c:168`, `ofdmframesync.c:255`), Abbildung `1 → +1.0, 0 → −1.0` (`ofdmframesync.c:1217`).
- Wann die m-Sequenz zurückgesetzt wird, unterscheidet sich zwischen `master` und `develop` – siehe Abschnitt 6.

### 3.4 Synchronisation

Dokumentiert:
- Sync-Sequenz einmal pro Frame (alle 136 ms) im Downlink; dieselbe Sequenz als Präambel im Random-Access-Burst des Clients [T S.39, S.74, S.76].
- Aufbau: S0 (zwei identische Hälften, grobe Zeit-/Frequenzschätzung nach Schmidl & Cox), danach längere Trainingssequenz S1 für die Feinschätzung. Abweichend vom Original wird **gegen die bekannte Sequenz korreliert**, nicht gegen das verzögerte Empfangssignal [T S.49].
- Erfassungsbereich der Grob-CFO: bis etwa ±2200 Hz in der Simulation (20 dB SNR, GSM-TU-Kanal) [T S.57]; Manual nennt ±2 kHz [M:prerequisites.md:13]. Standardabweichung der Grobschätzung < 0,005 Trägerabstände ab 20 dB SNR [T S.58].
- Äußere Schleife: bei jeder Sync-Sequenz neue Grobschätzung, gefiltert mit dem alten Pilot-Schätzwert (`coarse_cfo_filt_param = 0.8`, `config.txt:36`; `src/phy/phy_ue.c:172`).
- Startprozedur des Clients: Grob-CFO über 16 Subframes mitteln, dann **beide LOs des Transceivers nachstimmen** (`src/runtime/client.c:317-340`). Grund: Bei aktivem NCO-Ausgleich zeigt die Pilotphase eine sinusförmige Störung, deren Frequenz mit dem kompensierten Offset wächst; Ursache ungeklärt, vermutet im Transceiver [T S.64].
- **Im Uplink gibt es keine äußere Schleife.** Driftet ein Client, kann die BS ihn nicht mehr dekodieren; sie beendet nach Timeout die Verbindung, der Client assoziiert neu [T S.56]; #3 (offen).

Nur im Code: Erkennungsschwellen `plcp_detect_thresh = 0.35`, `plcp_sync_thresh = 0.30` (`ofdmframesync.c:115-116,375`), S0/S1-Erzeugung in `liquid-dsp/src/multichannel/src/ofdmframe.common.c`.

### 3.5 Verstärkungsregelung

- Die AD936x-AGC (fast_attack/slow_attack) ist unbrauchbar: Sie ändert die Verstärkung mitten im OFDM-Symbol [T S.46].
- Stattdessen Software-AGC: RSSI wird einmal pro Frame an der Sync-Sequenz gemessen, exponentiell gefiltert (`agc_rssi_filt_param = 0.25`), Sollwert −15 dB, Stellschwelle 3 dB (`config.txt:41,45,49`; `src/phy/phy_ue.c:426`; `src/runtime/client.c:143-152`).
- Client-TX-Gain aus der Symmetrieannahme: `txgain_client = bs_txgain + rxgain_client − bs_rxgain` [M:system_config.md:48-52]; `src/runtime/client.c:334-336`. Die BS überträgt dazu ihre Gains im Sync-Info-Symbol.
- **BS-RX-Gain und Client-TX-Gain sind nicht adaptiv** [M:system_config.md:54-55]; #2 (offen). BS-Vorgabe: rxgain 70, txgain 0 (`src/runtime/basestation.c:76-77`, `startup_scripts/S92basestation.sh`).

## 4. Rahmen- und Slotstruktur

### 4.1 Zeitraster

| Einheit | OFDM-Symbole | Samples @256 kHz | Dauer | Beleg |
|---|---|---|---|---|
| OFDM-Symbol | 1 | 68 | 265,625 µs | [T S.74] |
| Guard-Intervall zwischen Slots | 1 | 68 | 265,625 µs | [T S.39]; `phy_config.h:43` |
| Datenslot | 14 | 952 | 3,71875 ms | [T S.39]; `phy_config.h:41` |
| Subframe | 64 | 4352 | 17,0 ms | [A S.2]; `phy_config.h:45` |
| Frame | 512 (8 Subframes) | 34816 | 136,0 ms | [A S.2]; `phy_config.h:48` |
| Versatz UL gegen DL | 34 | 2312 | 9,03125 ms | `phy_config.h:49` (Thesis: „∼ 8 ms“, siehe 6) |

Pro Subframe: 4 DL-Datenslots, 4 UL-Datenslots, 1 DL-Control-Slot, 2 UL-Control-Slots [T S.39]. Pro Frame zusätzlich in Subframe 0: Sync-Slot im DL, Random-Access-Slot im UL [T S.39-40].

### 4.2 Lage der Slots im Subframe (Symbolindex 0…63)

Downlink (Thesis Anhang A.2/A.3; Code `src/phy/phy_bs.c:212-213,257`, `src/phy/phy_ue.c:272-273`):

| Symbole | Inhalt |
|---|---|
| 0–1 | DL-Control (beide Symbole mit Piloten, MCS 0) |
| 2–3 | Guard |
| 4–17 | DL-Datenslot 0 |
| 18 | Guard |
| 19–32 | DL-Datenslot 1 |
| 33 | Guard |
| 34–47 | DL-Datenslot 2 |
| 48 | Guard |
| 49–62 | DL-Datenslot 3 |
| 63 | Guard |

Nur Subframe 0: Symbol 59 = S0a, 60 = S0b, 61 = S1, 62 = Sync-Info, 63 = Guard (`src/phy/phy_bs.c:530-538`; Thesis A.1: Sync-Slot belegt Symbole 49–63, S0 an Position 10–11 → 59–60 [T S.74]). Der Client setzt nach Erkennung `rx_symbol = 62` (`src/phy/phy_ue.c:153`) und wertet in Subframe 0 statt Datenslot 3 die Sync-Info aus (`src/phy/phy_ue.c:398-412`).

Uplink (Thesis A.4/A.5; Code `src/phy/phy_ue.c:628,679-685`, `src/phy/phy_bs.c:331-337,384-385`):

| Symbole | Inhalt |
|---|---|
| 0–13 | UL-Datenslot 0 |
| 14 | Guard |
| 15–28 | UL-Datenslot 1 |
| 29 | Guard |
| 30 | UL-Control 0 (1 Symbol mit Piloten, MCS 0) |
| 31 | Guard |
| 32 | UL-Control 1 |
| 33 | Guard |
| 34–47 | UL-Datenslot 2 |
| 48 | Guard |
| 49–62 | UL-Datenslot 3 |
| 63 | Guard |

Nur Subframe 0: Random-Access-Slot anstelle von UL-Datenslot 3. Client sendet Symbol 50 = S0a, 51 = S0b, 52 = S1, 53 = Assoziationsanfrage; PTT ein bei 49, aus bei 54 (`src/phy/phy_ue.c:519-533`). Die BS sucht die Präambel ab Symbol 48 (`src/phy/phy_bs.c:567-576`).

### 4.3 Slotinhalte laut Thesis Anhang A

| Slot | Symbolfolge | MCS | Nutzlast | CRC | Inhalt |
|---|---|---|---|---|---|
| Sync | S0 S0 S1 P G | 0 | 3 Byte | 8 | Byte 0/1: Sendeleistung und Empfangsempfindlichkeit der BS |
| DL-Control | P P G G | 0 | 6 Byte | 8 | 10 Nibbles: 4× User-ID DL-Daten, 4× UL-Daten, 2× UL-Control; 0x0 = frei; gescrambelt |
| DL-Daten | (P D)×7 G | 0…6 | Tab. A.1 | 16 | logischer Kanal mit MAC-Nachrichten |
| UL-Daten | (P D)×7 G | 0…6 | Tab. A.1 | 16 | wie DL |
| UL-Control | P G | 0 | 3 Byte | 8 | ul_req, keepalive, control_ack … |
| Random Access | S0 S0 S1 P | 0 | 3 Byte | 8 | Byte 0: rachUserID, Byte 1: Zähler bisheriger Versuche |

Beleg: [T S.74-76].

Nutzlastgrößen der Datenslots: Die Thesis ist in sich widersprüchlich (Tab. 3.6 gegen Tab. A.1). Die Code-Formel ist `((7·40 + 7·32) · bps − 16) · rate` Bit (`src/phy/phy_common.c:120-125`).

| MCS | Tab. 3.6 [T S.35] | Tab. A.1 [T S.75] | Code-Formel, ganzzahlig in Byte |
|---|---|---|---|
| 0 | 62 | 62 | 62 |
| 1 | 93 | 93 | 93 |
| 2 | 125 | 125 | 125 |
| 3 | 187 | 187 | 187 (187,5 abgeschnitten) |
| 4 | 188 | 188 | 188 |
| 5 | 282 | 277 | 282 |
| 6 | 250 | 256 | 251 |

Die rechte Spalte ist hier nur aus der Formel gerechnet, nicht ausgeführt. OFFEN: Bestätigung per Referenzlauf, insbesondere für die punktierten MCS 1/3/5 (`fec_get_enc_msg_length`).

Steuer-Slots im Code: UL-Control/RA/Sync-Info `(32·2 − 16)·0,5 = 24 Bit = 3 Byte` (`src/phy/phy_common.c:128-134`). DL-Control: 5 Byte + CRC8 = 6 Byte → 112 codierte Bit = 56 QPSK-Symbole von 64 verfügbaren Datenträgern in zwei Pilot-Symbolen; 8 Träger bleiben leer (`src/phy/phy_bs.c:237-257`).

## 5. MAC laut Dokumentation

### 5.1 Zugriffsverfahren

- Zentral gesteuertes Hybrid-TDMA: garantierter Zugriff für assoziierte Clients, Slotted-ALOHA nur für die Erstanmeldung im RA-Slot [T S.37]. OFDMA und CDMA wurden wegen der Hardware-Toleranzen im Amateurfunk verworfen [T S.38-39].
- Scheduling-Periode = 1 Subframe = 17 ms; die BS teilt im DL-Control-Slot die 4 DL-, 4 UL-Daten- und 2 UL-Control-Slots des laufenden Subframes zu [T S.39, S.74].
- BS-Scheduler: Round-Robin; UL-Control-Slots reihum; höchstens 1 Broadcast-Slot pro Subframe (25 %); restliche DL-Slots an Clients mit Daten; UL-Slots an Clients mit offenen Anforderungen; vor jeder Zuteilung Prüfung auf Halbduplex-Überlappung [T S.51-52, Alg. 4.2].
- Client-Scheduler: läuft nach Empfang des DL-Control-Slots; muss zugeteilte Slots immer füllen (notfalls keepalive), weil die BS darauf schätzt; hängt im letzten zugeteilten Slot eine neue UL-Anforderung an („fast uplink request“) [T S.50-51, Alg. 4.1].
- Halbduplex-Folge: Ein Client kann pro Frame nur 27 von 32 Datenslots nutzen; und den DL-Control-Slot verpasst er, wenn er gleichzeitig im UL-Control sendet [T S.60, S.68].

### 5.2 Prozeduren

| Prozedur | Ablauf | Beleg |
|---|---|---|
| Erstzugang | DL-Sync → CFO-Schätzung → DL-Control lesen → Assoziationsanfrage im RA-Slot → `associate_response` über Broadcast-Slot mit User-ID und Timing Advance | [T S.40] |
| Leerlauf | UL-Control-Slots reihum (jeder Client einmal pro Frame = alle 136 ms); keepalive; BS trennt nach Inaktivität und sendet `session_end`; Client trennt, wenn Zuteilungen ausbleiben | [T S.41] |
| UL-Anforderung | `ul_req` mit Warteschlangengröße in Byte; BS teilt ab nächstem Subframe zu, bis die Größe abgearbeitet ist | [T S.41] |
| MCS-Wechsel | BS sendet `dl_mcs_info`/`ul_mcs_info`, Client quittiert mit `control_ack`, erst dann schaltet die BS um; Client kann per `mcs_change_req` anstoßen | [T S.41, S.77-80] |
| Daten | Ethernet-Frames als SDU, Fragmentierung mit seqNr/fragNr/Final-Flag | [T S.41, S.79] |

Zeitkonstanten im Code: `TMR_USER_INACTIVE 200` Subframes (3,4 s), `MAX_RESPONSE_TIME 32` Subframes (`src/mac/mac_config.h:29,33`). Automatische MCS-Wahl gibt es nicht; der Client setzt die MCS per Kommandozeile [M:system_config.md:19-22]; #11 (offen). Kein Backoff bei RA-Kollisionen (`src/phy/phy_ue.c:448-449`, TODO).

### 5.3 Logischer Kanal und Nachrichten

- Ein logischer Kanal pro Slot: MAC-Nachrichten hintereinander, CRC am Ende [T S.41-42, Fig. 3.7].
- Nachrichten haben feste Länge oder ein Längenfeld; Kopf beginnt mit 3 Bit ctrlID [T S.77-80].
- Unbenutzter Rest wird im Code mit `rand()` gefüllt (`src/mac/mac_channels.c:112-114`). Folge für die Verifikation: Slot-Nutzlasten sind nicht deterministisch, solange der Füller nicht fixiert wird.

Nachrichten laut Thesis Anhang B und Code (`src/mac/mac_messages.h:35-49`, `src/mac/mac_messages.c:27-58`):

| Nachricht | Richtung | ctrlID | Länge Kopf | Felder (MSB zuerst im ersten Byte) |
|---|---|---|---|---|
| associate_response | DL | 001 | 3 Byte | userID 4, rachUserID 4, response 3, protoVersion 2, timingAdvance 8 |
| dl_mcs_info | DL | 010 | 1 | MCS 5 |
| ul_mcs_info | DL | 011 | 1 | MCS 5 |
| timing_advance | DL | 100 | 2 | timingAdvance 13 (Einheit Ts = 3,90625 µs) |
| session_end | DL | 101 | 1 | reserviert |
| dl_data | DL | 111 | 3 | Länge 12, Final 1, seqNr 3, fragNr 5, danach Nutzdaten |
| ul_req | UL | 001 | 2 | Warteschlangengröße 13 |
| channel_quality | UL | 010 | 1 | „TBD“ |
| keepalive | UL | 011 | 1 | 0 |
| control_ack | UL | 100 | 1 | ackedCtrlID 3 |
| mcs_change_req | UL | 101 (Code) | 1 | UL-Flag 1, MCS 4 |
| ul_data | UL | 111 | 3 | wie dl_data |

Die Feldbreiten stammen aus dem Code (`src/mac/mac_messages.c:84-90,132-134,157-162,231-233`); die Thesis zeigt nur Bitlineale.

### 5.4 ARQ und Netzanbindung

- Thesis/v1.0.0: nur unbestätigter Modus; CRC-fehlerhafte Kanäle werden verworfen [T S.42-43]; [P F.8].
- v2.0.0-rc1: Selective-Repeat-ARQ zusätzlich, automatisch für IPv4-TCP aktiviert; neue Nachrichten `dl_data_ack`/`ul_data_ack`, geänderte Datenköpfe (#37, #10).
- Netz: TAP-Device `tap0`, Ethernet-Frames als MAC-SDU, MTU 1550 (`src/mac/mac_config.h:41`); BS lernt User-ID ↔ Ethernet-Adresse aus dem Uplink [T S.43]. Maximale Framegröße laut Folien 1900 Byte [P F.8].

## 6. Abweichungen Dokumentation ↔ Code (`master`, 8c70b68)

Jede Zeile ist ein Punkt, an dem man mit der Thesis als Vorlage **falsche HDL** bauen würde.

| Nr. | Thema | Dokumentation | Code | Folge |
|---|---|---|---|---|
| 1 | UL/DL-Versatz | „∼ 1/2 subframe length, i.e. 8 ms“ [T S.39] | `DL_UL_SHIFT 34` Symbole = 2312 Samples = 9,03 ms (`src/phy/phy_config.h:49`) | Zeitbasis nur aus dem Code nehmen |
| 2 | Pilotlage im DL-Datenslot | P D P D … ab Slotbeginn [T S.75] | Pilotmuster wird ab Symbol 3 kopiert (`src/phy/phy_common.c:219`), Daten ab Symbol 4 (`src/phy/phy_bs.c:212`). Ergebnis: Slot beginnt mit D, enthält 6 P- und 8 D-Symbole, und das Guard-Symbol davor ist als Pilot-Symbol markiert | DL-Mapping in v1.0.0 weicht von Thesis **und** vom UL ab; in `develop` korrigiert (Commit 4989434) |
| 3 | Reset der Pilot-m-Sequenz | nicht dokumentiert | UL: Reset vor **jedem** Pilot-Symbol (`src/phy/phy_ue.c:541`, `src/phy/phy_bs.c:607`); DL: Reset nur an der Sync-Sequenz (`src/phy/phy_bs.c:531`) | in `develop` vereinheitlicht: Reset je Slotbeginn (Commit c875a1e) |
| 4 | DL-Sendeverhalten im Leerlauf | nicht dokumentiert | BS sendet Piloten in jedem Pilot-Symbol, auch ohne Daten (`src/phy/phy_bs.c:539-543`); DL etwa 50 % aktiv (#9) | in `develop`: BS schweigt, Tastgrad etwa 4 % (#20) |
| 5 | Sync-Info Bytefolge | Byte 0 = Sendeleistung, Byte 1 = Empfangsempfindlichkeit [T S.74] | Byte 0 = `rxgain`, Byte 1 = `txgain` (`src/phy/phy_bs.c:135-136`, `src/phy/phy_ue.c:342-343`) | Code maßgeblich |
| 6 | Nutzlastgrößen MCS 5/6 | 282/250 bzw. 277/256 | Formel ergibt 282/251 | siehe 4.3 |
| 7 | `associate_response` | TimingAdvance als eigene Zeile nach 16 Bit [T S.77] | 8 Bit, Kopf 3 Byte (`src/mac/mac_messages.c:31,90`) | max. 255 Samples |
| 8 | `mcs_change_req` ctrlID | „011“ (kollidiert mit keepalive) [T S.80] | Enum-Wert 13 → 0b101 (`src/mac/mac_messages.h:47`) | Tippfehler der Thesis |
| 9 | seqNr-Breite | Bitlineal ohne Zahl | Kopf 3 Bit (`src/mac/mac_messages.c:161`), Zähler aber modulo 4 mit Kommentar „2 bits“ (`src/mac/mac_fragmentation.c:24`) | nur MAC, bleibt auf dem ARM |
| 10 | rachUserID | zufällige 4-Bit-ID [T S.79] | `rand() % MAX_USER`, als ganzes Byte gesendet (`src/phy/phy_ue.c:465-467`) | – |
| 11 | RA-Burst-Beginn | „start sending at the beginning of the slot“ [T S.76] | S0a bei Symbol 50, Slot 3 beginnt bei 49 (`src/phy/phy_ue.c:522`) | Timing-Advance-Bezug liegt auf Symbol 53 (`src/phy/phy_bs.c:581`) |
| 12 | Nibble-Reihenfolge DL-Control | „four bit fields“ ohne Reihenfolge [T S.75] | C-Bitfeld-Union, `h4` zuerst deklariert (`src/phy/phy_common.h:42-48`). Bei GCC/ARM little-endian liegt das zuerst deklarierte Feld in den **niederwertigen** Bits; `h4` wäre dann das Low-Nibble | ABI-abhängig; per Referenz-Dump verifizieren (OFFEN) |
| 13 | Pilot-Interpolation | „second order polynomial“ [T S.50] gegen „linear“ [T S.72] | nicht geprüft | OFFEN |
| 14 | Ausgangsleistung | −6 dBm [T S.61, S.72]; „∼ 0 dBm“ [T S.63]; „about 0 dBm“ [A S.6] | TX-Gain 0 dB = Maximum (`src/platform/pluto.h:28`) | Doku uneinheitlich |
| 15 | AGC-Stellzeitpunkt | „just before the next synchronization sequence“ [T S.46] | RSSI-Update bei Subframe 0, nach Symbol 47 (`src/phy/phy_ue.c:423-431`); der IIO-Schreibzugriff folgt asynchron im RX-Thread (`src/runtime/client.c:143-152`) | im FPGA taktgenau möglich |
| 16 | Konfigschlüssel | `rx_bandwidth`, `ptt_delay_comp_us` (`config.txt:56-57`) | gelesen werden `rx_bandwdith` und `ptt_delay_comp` (`src/platform/pluto.c:320,322`) → beide Werte wirkungslos | PTT-Schlüssel in `develop` korrigiert (#41) |
| 17 | Option `-f` | UL wird automatisch um 4,8 MHz versetzt [M:system_config.md:59-60] | `ul_frequency = −1 + dl_frequency − dl_lo`; nur bei > 0 übernommen und dann **als absolute Frequenz** (`src/runtime/client.c:79,381-382,427-428`). Laut Code-Lektüre ergibt z. B. `-f 439702000` ein `ul_lo` von 1999 Hz; nicht ausgeführt | Bedienfehlerquelle bei Pluto-Vergleichsmessungen; in `develop` unverändert |
| 18 | Pilot-Symbol-Konfig | `pilot_symbols` konfigurierbar (`config.txt:26-28`) | Parser zählt falsch (`num_data_sc++` statt Pilotzähler) und setzt `pilot_symbols_per_slot = 0` (`src/phy/phy_config.c:75-89`) | nur Standardbelegung verwenden; in `develop` korrigiert |

## 7. Versionslage und On-Air-Kompatibilität

| Stand | Commit | Datum | Firmware-Artefakt | Luftschnittstelle |
|---|---|---|---|---|
| v0.1 | 34351fa | 2020-06-17 | `pluto.frm` | wie v1.0.0 (Differenz nur Startskripte/LLDP) |
| **v1.0.0** | 8606154 | 2020-06-18 | `pluto.frm`, `pluto-0.31-mod.sysroot.zip` | „The first working version“; im Manual verlinkt |
| `master` (lokal) | 8c70b68 | 2020-09-08 | – | identisch zu v1.0.0 (Differenz nur README, LICENSE, CHANGELOG) |
| v2.0.0-rc1 (Pre-Release) | 7049f88 | 2020-10-11 | `HNAP-v2.0.0-rc1.zip` | **inkompatibel zu v1.0.0** |
| `develop` | 6e97be6 | 2020-11-23 | – | wie rc1 plus UL-Frequenzkorrektur (#50), Konfig-Persistenz |
| `netfilter`, `demo_mode` | – | bis 2021-02-02 | – | Netzwerk-/Demo-Erweiterungen, nicht gemergt |
| `singlecarrier_phy` | 733dafb | 2020-07-07 | – | experimentelle Einträger-PHY, nicht integriert (#25) |

Belege: `git diff --stat v1.0.0 master` (nur 3 Doku-Dateien), `git log master..origin/develop` (27 Commits), GitHub-Releases.

Was v2.0.0-rc1 an der Luftschnittstelle ändert:
- Pilotmuster im DL-Datenslot auf die Thesis-Definition korrigiert (Commit 4989434, „Default assignment of pilots in time domain did not match specification“).
- Pilot-m-Sequenz wird in UL und DL am Slotbeginn zurückgesetzt (Commit c875a1e, neuer Zustand `PILOT_RESET`).
- BS sendet nur noch in zugeteilten Slots; der Client empfängt nur noch dort (Commit 14c2cd8). Release-Notiz: „**Necessary for operation with RX/TX switch!**“. Hintergrund: Bis dahin verfolgte der Client DL-Piloten auch während er selbst sendete – Verstoß gegen Halbduplex (#20, Kommentar).
- Erste Verstärkungseinstellung des Clients mit `fast_attack` statt `slow_attack` (Commit de7a3be).
- MAC: ARQ, neue Nachrichten-IDs 6 und 14, `do_ack`-Flag im Datenkopf (#37).
- PR #20 wörtlich: „This PR makes the BS and Client software incompatible with previous versions!“
- `PROTO_VERSION` ist in beiden Ständen 0 (`src/mac/mac_messages.h:29`; `origin/develop:src/mac/mac_messages.h:30`). Das Feld taugt also nicht zur Unterscheidung.

Folgerung für die Abnahme: „Kompatibel mit bestehenden Pluto-Stationen“ ist nur definiert, wenn die Firmware der Gegenstelle feststeht. Die vorhandene bit-genaue Referenz (lokaler Checkout) ist v1.0.0-Verhalten. Technisch sinnvoller für PA-Betrieb und Halbduplex ist der rc1-Stand. Die HDL sollte die betroffenen Punkte (Pilotlage, Sequenz-Reset, DL-Austastung) parametrierbar halten, bis das entschieden ist.

## 8. Hardware-Anforderungen laut Dokumentation

### 8.1 Referenzoszillator

- Der Original-TCXO des Pluto (40 MHz, 25 ppm) ist ungeeignet: bis etwa 10–11 kHz Ablage bei 440 MHz, erfassbar sind nur ±2 kHz; dazu bis zu 25 µs/s Taktdrift (etwa 6 Samples pro Sekunde) [M:prerequisites.md:12-16]; [T S.47-48].
- Mindestgenauigkeit laut Thesis: 5 ppm; eingesetzt wurde 0,5 ppm (Epson TG-5006CJ-51H) [T S.63]; [A S.5].
- Messung: 25-ppm-TCXO driftet in der ersten Stunde um etwa 1000 Hz, der 0,5-ppm-TCXO etwa 50-mal weniger [T S.63].
- Behelf ohne Tausch: `fw_setenv xo_correction <Hz>` in 100-Hz-Schritten um 40 000 000, oder `-f` am Client in 2-kHz-Schritten, Kalibrierwerkzeug `client-calib` [M:advanced_config.md:16-28]; [M:usage.md:39-43].
- Die UL-Frequenzkorrektur als reiner Offset ist nur bei eng benachbarten Bändern richtig; skaliert wird erst in `develop` (#43, #50).

### 8.2 Filter, Antenne, Duplex

- Der Pluto hat kein analoges Bandfilter. Gemessen: Mischprodukt 3. Ordnung bei 1,319 GHz mit −10 dBc, 5. Ordnung −18 dBc; gefordert wären −55 dBc [T S.61].
- Empfangsseitig mischt der Direktmischer auch 3·f_LO herunter. Mit 2,4-GHz-Antennen empfängt man die Oberwelle statt des Nutzsignals; die CFO-Schätzung sieht dann −3·f_e [T S.64]. Daher: UHF-Antennen Pflicht [M:prerequisites.md:4,9].
- Empfehlung der Thesis: Bandpass/Tiefpass mit breitem Übergang (440 MHz durchlassen, ab 1,3 GHz sperren) vor einem Einsatz mit PA [T S.61, S.64].
- **Duplexer/Weiche: nicht dokumentiert.** Die Thesis setzt für die BS Vollduplex voraus und verzichtet nur beim Client auf den Duplexer [T S.27]. Aufbau, Sperrdämpfung und getrennte TX/RX-Ports der BS sind nirgends beschrieben. OFFEN.
- Am Client bleibt der eigene TX-LO während des Empfangs an; Abschalten wurde diskutiert, nicht umgesetzt (#4, offen).

### 8.3 Endstufe und PTT

- Linearer Verstärker nötig (OFDM). Bei PAPR ≈ 10 bräuchte man für 15 W mittlere Leistung eine 150-W-PA [T S.72].
- Ausgangsleistung des Pluto: −6 dBm bis etwa 0 dBm (Doku uneinheitlich, siehe 6 Nr. 14). Zu wenig für HF-VOX, deshalb PTT-Signal [T S.72].
- PTT: Pin **MIO0** des Pluto, 1,8-V-Pegel [M:prerequisites.md:25-26]; Code: sysfs-GPIO 906 + 0 (`src/platform/pluto_gpio.h:27,29`).
- **Maximal zulässige TX/RX-Umschaltzeit der PA: 265 µs** = ein Guard-Symbol [M:prerequisites.md:24]; [T S.39].
- PTT-Zeitsteuerung im Code: PTT ein im Guard-Symbol vor dem Slot, aus im Guard-Symbol danach (`src/phy/phy_ue.c:546-551,635-639,692-713`). Die Flanke wird per Software-Timer verzögert (`pthread_cond_timedwait`, `CLOCK_REALTIME`; `src/platform/pluto_gpio.c:165-195,202-239`), Verzögerung = Pufferlaufzeit minus `ptt_delay_comp` (Vorgabe 200 µs; `src/platform/pluto.h:38`, `src/platform/pluto.c:399,495-499`, `src/runtime/client.c:229-230`).
- Nur der Client erzeugt PTT (`src/runtime/client.c:435`); in `basestation.c` kommt kein PTT vor.
- **PA-Tests wurden nie durchgeführt** [M:prerequisites.md:28]; [T S.61]; [W:about.md:44].

### 8.4 Transceiver-Konfiguration des Pluto (AD9363)

Dokumentiert in [T S.45-47], umgesetzt in `src/platform/pluto.c` und `AD9361_256kSPS.ftr`:

| Stufe | Wert | Beleg |
|---|---|---|
| ADC-Rate | 65,536 MS/s | `AD9361_256kSPS.ftr:7-8` (RTX/RRX) |
| Halbbandfilter HB3/HB2/HB1 | je ÷2 → 8,192 MS/s | `AD9361_256kSPS.ftr:7-8` |
| AD936x-FIR | 128 Taps, RX ÷4 (Gain −6 dB), TX ×4 (Gain 0) → 2,048 MS/s | `AD9361_256kSPS.ftr:5-6`; [T S.45-46] |
| FIR im Pluto-FPGA | ÷8 / ×8 → 256 kS/s | [T S.46]; `src/platform/pluto.c:193,363-364` |
| analoge Bandbreite | TX 1 701 126 Hz, RX 1 703 632 Hz | `src/platform/pluto.c:286,292` |
| Durchlassbereich gesamt | 85,3 kHz (Fpass 0,682667 MHz ÷ 8), Sperrdämpfung 80 dB | [T S.46] |
| RF-Ports | RX `A_BALANCED`, TX `A` | `src/platform/pluto.c:289,295` |
| RX-Gain | −1 … 73 dB, manuell | `src/platform/pluto.h:26-27`; [M:system_config.md:40] |
| TX-Gain | −89 … 0 dB | `src/platform/pluto.h:28-29` |
| Sample-Skalierung TX | `int16 = 8196.0 · x` (nicht 8192) | `src/platform/pluto.c:219-220` |
| Sample-Skalierung RX | `x = int16 / 2048.0` | `src/platform/pluto.c:264` |

Das ÷8-/×8-Filter ist Teil des ADI-Pluto-Designs. In einem vorliegenden adi-hdl-Baum heißt es `rx_fir_decimator`/`tx_fir_interpolator`, Faktor 8, Koeffizienten aus `library/util_fir_int/coefile_int.coe` (`/home/kevin/openwifi/openwifi-hw/adi-hdl/projects/pluto/system_bd.tcl:205-221`). OFFEN: ob diese Fassung mit der HDL in plutosdr-fw v0.31 übereinstimmt.

Gemessene Aussendung ohne PA: −16 dB bei 100 kHz Ablage (gefordert −10), −58 dB bei 240 kHz (gefordert −43) [T S.61].

### 8.5 Rechenplattform und Echtzeit

- Pluto: Zynq-7010, Cortex-A9 Dual-Core 667 MHz, 512 MB RAM [T S.44]; [P F.9].
- Voraussetzungen: zweiter CPU-Kern aktiv und isoliert (`fw_setenv maxcpus 2 isolcpus=1`), sonst kein Echtzeitbetrieb [M:installation.md:17-23]; [M:usage.md:20-23]. PREEMPT-RT-Kernel (plutosdr-fw v0.31, Linux 4.19, `patch-4.19-rt1`) [M:building_the_fw.md:4,43-44,78].
- IIO-Puffer: 2 OFDM-Symbole = 136 Samples = 531,25 µs pro Puffer (`src/runtime/client.c:43,422`); Kernelpuffer TX 4, RX 6 (`src/platform/pluto.h:32-33`; Thesis nennt N = 4 [T S.47]). Erwartete TX-Latenz 2,125 ms [T S.47].
- Fünf Threads: PHY-RX und PHY-TX auf dem isolierten Kern 1, MAC-Scheduler, RX-Slot (Demod/Viterbi/MAC), TAP auf Kern 0 [T S.48]; `src/runtime/client.c:36-40`.
- Laufzeitausgleich der Pufferkette: `DL_UL_SHIFT_COMP_BS 9`, `DL_UL_SHIFT_COMP_UE 8` Symbole (`src/phy/phy_config.h:65-66`); in der Simulation 0 (`:69-70`). Diese Werte sind an die Pluto-Latenz gebunden.

## 9. Leistungszahlen und bekannte Einschränkungen

### 9.1 Durchsatz und Latenz

- Theoretisches Maximum eines Clients: `Slotgröße · 27 / 136 ms`; 5 Byte pro Slot gehen für Kanal-/MAC-Kopf ab [T S.68].
- UDP (iperf, Kabel, −20 dBm): 86 / 130 / 184 / 284 / 284 / 434 / 380 kbps für MCS 0…6 [T S.68]. TCP liegt darunter (ACKs, Halbduplex).
- Website: „~350 kbit/s in the lab“ [W:about.md:37]; README: „up to 400kbps … <150ms RTT“ (README.md:11).
- Latenz, Theorie: UL im Mittel 113,9 ms, Jitter 39,3 ms; DL im Mittel 12,4 ms, Jitter 4,9 ms [T S.58-59]. Der UL-Wert wird von der Wartezeit auf den eigenen UL-Control-Slot (0…136 ms) bestimmt.
- Ping gemessen: 145,1 ms RTT, Jitter 39,9 ms [T S.69]. VoIP-Test (8 kbps, 20-Byte-Pakete): Paketverlust deutlich unter 1 % [T S.69-70].

### 9.2 Rechenzeit auf dem Pluto (µs, Mittel / Maximum)

| MCS | RX-Slot gesamt | davon Demod | davon Viterbi | TX-Slot gesamt |
|---|---|---|---|---|
| 0 | 463 / 745 | 109 / 192 | 290 / 342 | 244 / 353 |
| 1 | 654 / 808 | 106 / 183 | 479 / 649 | 296 / 413 |
| 2 | 1323 / 1955 | 614 / 1213 | 569 / 668 | 389 / 500 |
| 3 | 1704 / 2351 | 604 / 1220 | 946 / 1499 | 527 / 675 |
| 4 | 1887 / 2659 | 849 / 1482 | 844 / 943 | 553 / 744 |
| 5 | 2506 / 3302 | 792 / 982 | 1430 / 2026 | 747 / 841 |

Quelle: [T S.66-67, Tab. 5.1/5.2]. Ein Slot dauert etwa 3,9 ms; bei MCS 5 reicht die Zeit für RX + TX auf einem Kern nicht mehr [T S.66]. FFT + Entzerrung pro 2-Symbol-Puffer: 109 µs im Mittel, 225 µs maximal bei 531 µs Budget [T S.66-67].

### 9.3 BER-Simulation

- AWGN + GSM-TU-Mehrweg: Codiergewinn 3–5 dB gegenüber uncodiert; 64-QAM r=3/4 läuft ab etwa 25 dB SNR in einen Fehlerboden, begrenzt durch die pilotbasierte Schätzung [T S.54].
- Zusätzlich Rayleigh-Fading (20 Hz Doppler): selbst MCS 0 kommt nicht unter 10⁻⁴; Fehler treten gebündelt auf (im Mittel 40 Bitfehler pro fehlerhaftem Slot) [T S.56-57].
- UL schlechter als DL, weil im UL die äußere Synchronisationsschleife fehlt [T S.54-56].

### 9.4 Bekannte Einschränkungen (dokumentiert oder als Issue offen)

| Einschränkung | Beleg |
|---|---|
| Nur Labortests (Kabel oder selber Raum); keine Aussage zu großem Delay Spread und großer Laufzeit | [T S.71-72] |
| Keine PA-/Reichweitentests | [M:prerequisites.md:28]; [W:about.md:43-45] |
| MCS 5 instabil (CPU) | [M:system_config.md:33]; [T S.68] |
| Kein UL-AGC, BS-Gain fest | #2; [M:system_config.md:54-55] |
| Kein UL-Resync bei Drift | #3 |
| Keine automatische Ratenanpassung; `channel_quality` undefiniert | #11; [T S.79] |
| Kein Betrieb mehrerer BS auf dem Kanal | #7 |
| Kein RA-Backoff | `src/phy/phy_ue.c:448-449` |
| Scheduler-Fairness unter Hochlast unvollständig | #6 |
| Oberwellen ohne Filter über Grenzwert | [T S.61] |
| Phasenstörung bei NCO-Kompensation, Ursache ungeklärt | [T S.64] |
| Sicherheit: iiod (TCP 30431) über tap0 erreichbar – jeder Client kann den Transceiver der BS umstellen | #8, Kommentar vom 2020-07-16 |
| Simulation baut nicht mit GCC 10 | #38 |

## 10. Projektstatus

- Entstehung: Master-Arbeit 2019/2020 bei Rohde & Schwarz München, betreut von DL1COM und DG8NGN [W:about.md:3-4]; [A S.1].
- Veröffentlichungen: v0.1 (2020-06-17), v1.0.0 (2020-06-18), CQ DL 7+8/2020, SDRA-Vortrag 2020-06-28, Thesis online 2020-09-08, v2.0.0-rc1 (2020-10-11) [W:_posts].
- Letzte Code-Aktivität: 2021-02-02 (Zweig `netfilter`, PR #58). Letztes Issue: #60 vom 2021-01-22. Changelog-PR für 2.0.0 (#40) ist bis heute offen; ein stabiles v2.0.0 gibt es nicht.
- Manual und Website sind seit September 2020 inhaltlich unverändert. Das Manual beschreibt v1.0.0; die Pflege für das nächste Release ist als #29 offen.
- Agenda der Autoren (unerledigt): Einträger-PHY, Reichweitentests mit PA, Einsatz an einem realen HAMNET-70-Einstieg [W:about.md:41-45].
- Einträger-PHY (#25): 300 kSym/s, RRC, LMS-Entzerrer mit 8 Taps, Zadoff-Chu-Sync (119 Symbole), 40 Trainingssymbole + 520 Datensymbole pro Slot; nicht in `develop` integriert. Motivation: geringeres PAPR. Für die FPGA-Portierung nicht relevant, solange OFDM das Ziel ist.

## 11. Relevanz für die FPGA-Portierung auf LibreSDR

### 11.1 Was die Dokumentation für die Aufteilung PL/PS hergibt

- Die zeitkritische Kette ist heute: IIO-Puffer (531 µs) → FFT/Entzerrung/CFO je Symbol → Slot-Demod/Deinterleave/Viterbi (bis 3,3 ms) → MAC. Der Engpass ist laut Messung Viterbi, danach die QAM-Soft-Demodulation [T S.66]. Beides sind naheliegende PL-Blöcke.
- Der MAC-Scheduler läuft einmal pro Subframe (17 ms) und hat weiche Fristen. Er kann auf dem ARM bleiben.
- Mit PHY in der PL entfallen RT-Kernel-Zwang, CPU-Isolation und die Pufferlatenz von 2,1 ms; die Konstanten `DL_UL_SHIFT_COMP_*` müssen dann neu bestimmt werden (siehe 11.2).

### 11.2 Timing-Anforderungen in Samples @ 256 kHz

| Anforderung | Wert | Herkunft |
|---|---|---|
| OFDM-Symbol | 68 | 3.1 |
| Subframe / Frame | 4352 / 34816 | 4.1 |
| UL-Rahmen liegt an der BS-Antenne hinter dem DL-Rahmen | 34 Symbole = 2312 | `src/phy/phy_config.h:49` |
| Zeit von Ende DL-Control (Symbol 1) bis Beginn UL-Slot 0 | 32 Symbole = 2176 Samples = 8,5 ms, abzüglich Timing Advance und eigener Pipeline | aus 4.2 gerechnet |
| TX/RX-Umschaltfenster (PA, PTT) | 1 Symbol = 68 Samples = 265,6 µs | [M:prerequisites.md:24] |
| Timing-Advance-Auflösung | 1 Sample = 3,90625 µs | [T S.78] |
| Laufzeit hin und zurück bei 30 km | 200 µs ≈ 52 Samples | [T S.78] |
| AGC-Stellfenster | einmal pro Frame, vor der Sync-Sequenz (nach DL-Symbol 47 in Subframe 0) | `src/phy/phy_ue.c:423-431` |
| BS: Scheduler-Start | nach TX-Puffer 23 von 32 (Symbol 46/47 des DL-Subframes) | `src/runtime/basestation.c:198` |

Folgerungen:
- Der Client hat nach dem Dekodieren des DL-Control-Slots rund 8,5 ms, um den ersten UL-Slot zu füllen. Bleibt der MAC auf dem ARM, muss der Weg „DL-Control dekodiert → ARM → UL-Slotdaten zurück in die PL“ sicher darunter bleiben. Das ist die härteste PS/PL-Frist.
- Der UL-Sendezeitpunkt des Clients ist auf den empfangenen DL-Rahmen bezogen (`src/phy/phy_ue.c:160`, `src/runtime/client.c:200-231`). In der PL muss das ein samplegenauer Zähler leisten, der von der Sync-Erkennung gesetzt und um Timing Advance korrigiert wird.
- PTT kann in der PL samplegenau erzeugt werden; die Software-Timer-Lösung mit 200 µs Korrekturwert entfällt.

### 11.3 Punkte, die die On-Air-Kompatibilität bestimmen

1. Referenzstand festlegen (v1.0.0 oder rc1/develop), siehe Abschnitt 7.
2. Abtastrate exakt 256 kHz und dieselbe spektrale Formung. Am LibreSDR muss die Kette AD9361-FIR (128 Taps, ÷4/×4) plus ÷8/×8 in der PL nachgebildet oder gleichwertig ersetzt werden; die Maske aus 2.3 ist das Kriterium.
3. Trägerbelegung −20…+19 mit Daten auf DC.
4. Sync-Sequenzen S0/S1 und Pilot-m-Sequenz bit-genau aus dem liquid-dsp-Fork.
5. FEC, Punktierung, Interleaver, Scrambler-Maske, CRC, Bit-Packing bit-genau aus liquid-dsp/libfec.
6. Slotlagen und UL/DL-Versatz aus Abschnitt 4 (Code, nicht Thesis).
7. Frequenzgenauigkeit: Gegenstelle erfasst nur ±2 kHz; als Client muss der LibreSDR beide LOs nachstimmen oder gleichwertig kompensieren.
8. Sync-Info-Inhalt (Gains der BS) und die daraus abgeleitete Client-Sendeleistung; die Gain-Skalen von AD9363 (Pluto) und AD9361 (LibreSDR) sowie die HF-Frontends sind nicht zwingend gleich. OFFEN.

### 11.4 Was die Dokumentation für den LibreSDR offen lässt

- Der LibreSDR kommt in der gesamten HNAP-Dokumentation nicht vor.
- Keine Angaben zu Duplexfilter, LNA, PA-Typ, Koax-Relais oder Sequencer.
- Keine Angaben zu PL-Ressourcen; die Autoren haben den FPGA nie benutzt.

## 12. OFFEN (nicht belegt, nicht raten)

1. Welche Firmware-Version läuft auf den Pluto-Gegenstellen, gegen die abgenommen wird (v1.0.0 oder v2.0.0-rc1/develop)?
2. Gibt es überhaupt HNAP-Stationen im Regelbetrieb? Dokumentiert ist nur Laborbetrieb.
3. Nibble-Reihenfolge im DL-Control-Byte (Bitfeld-ABI) – per Referenz-Dump zu bestätigen.
4. Pilot-Interpolation linear oder quadratisch (Thesis widersprüchlich).
5. Exakte Nutzlastgrößen für MCS 1/3/5/6 – per Referenzlauf zu bestätigen.
6. Wird DL-Datenslot 3 in Subframe 0 vom BS-MAC ausgespart (er kollidiert mit der Sync-Sequenz)? Im Rahmen dieser Recherche nicht in `mac_bs.c` nachvollzogen.
7. Stimmt die ÷8-FIR des vorliegenden adi-hdl-Baums mit der in plutosdr-fw v0.31 überein (Koeffizienten, Gruppenlaufzeit)?
8. Referenzoszillator des LibreSDR: Genauigkeit, Abstimmbarkeit, externer Referenzeingang – in der HNAP-Doku naturgemäß nicht behandelt.
9. Auswirkung des AD9361-DC-Offsets auf den Datenträger bei Bin 0.
10. Ursache der sinusförmigen Phasenstörung bei NCO-Kompensation [T S.64]; ob sie am LibreSDR ebenfalls auftritt.
11. Duplex-Entkopplung der BS (TX 439,7 / RX 434,9 gleichzeitig): keine Zahlen in der Doku.
12. Inhalt des SDRA-Vortragsvideos und der Telegram-/Groups.io-Diskussionen.
13. Tatsächliche Ausgangsleistung (−6 dBm oder 0 dBm).

## 13. Quellen (URLs)

- Manual: https://manual.hnap.de/ – Quelltext https://github.com/HAMNET-Access-Protocol/manual.hnap.de
- Website: https://hnap.de/ – Quelltext https://github.com/HAMNET-Access-Protocol/hnap.de
- Thesis: https://hnap.de/assets/pdf/Masterthesis%20-%20Design%20of%20a%20Radio%20Communications%20Protocol%20for%20HAMNET%20Access%20in%20the%2070cm%20Amateur%20Radio%20Band.pdf (SHA-256 der abgerufenen Datei: f8bf85e0bebcf6faebf953aa2f8bfce49af37ea9f303ea83f36b005a18550094)
- Folien: https://hnap.de/assets/pdf/Presentation%20-%20HNAP4PlutoSDR.pdf
- Artikel (en/de): https://hnap.de/assets/pdf/Article%20-%20HNAP4PlutoSDR%20-%20HAMNET%20on%2070cm%20with%20the%20PlutoSDR.pdf , https://hnap.de/assets/pdf/Artikel%20-%20HNAP4PlutoSDR%20-%20HAMNET%20auf%2070cm%20mit%20dem%20PlutoSDR.pdf
- Code: https://github.com/HAMNET-Access-Protocol/HNAP4PlutoSDR (Issues, Releases, Zweige), https://github.com/HAMNET-Access-Protocol/liquid-dsp , https://github.com/HAMNET-Access-Protocol/libfec
- Vortrag (nicht ausgewertet): https://www.youtube.com/watch?v=AMATF5XX71o
- Projektankündigung 44net-Liste: https://mailman.ardc.net/mailman3/hyperkitty/list/44net@mailman.ampr.org/thread/F22JQJI24T5BZ3G3FFMU6SRZGRCXH4YQ/
