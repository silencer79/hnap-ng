# C4r – Vorverzerrung im Sender (Naht)

Stand 2026-12-04. Von Kevin beauftragt. Eine Tabelle Verstärkung(Betrag) im Sender gleicht die Krümmung der Endstufe
aus (Messung und Begründung: `ng/fpga/schlussbericht.md`, Abschnitt „Kennlinie der BS-Endstufe"). Dieses Blatt legt
fest, was zwischen FPGA, Programm, Weboberfläche und PC-Werkzeug gilt. Vorbild für alle Teile ist die
Spitzenbegrenzung (Stand C4q, `ng_spitze`): gleiche Muster, gleiche Stellen.

## 1 Lage

`hnap_rate_tx` → `ng_spitze` → **`ng_vorverz`** → TX-FIFO (`ng/rtl/ng_top.v`), bei 2,048 MS/s. Die Vorverzerrung ist
das letzte Glied vor dem Wandler.

## 2 Baustein `ng/rtl/ng_vorverz.v`

```verilog
module ng_vorverz (
    input  wire               clk, rst,
    input  wire               en,                    // 0: out = in, kombinatorisch, ohne Verzug (exakt wie ohne Baustein)
    input  wire               in_stb,
    input  wire signed [15:0] in_i, in_q,
    output wire               out_stb,
    output wire signed [15:0] out_i, out_q,
    input  wire               tab_we,                // ein Takt je Wort
    input  wire [8:0]         tab_addr,
    input  wire [31:0]        tab_data,              // [31:16] gr, [15:0] gi, je s16 mit 14 Bruchbits (16384 = 1,0)
    input  wire               sat_clr,               // ein Takt: sat löschen
    output reg                sat                    // merkt sich: Ausgang lief an den Anschlag (nur mit en = 1)
);
```

Rechnung je Wert, bitgenau (Modell `ng/sim/vorverz_fest.py`):

```
m2  = in_i*in_i + in_q*in_q                      (u32)
idx = (m2 >> 21) > 511 ? 511 : (m2 >> 21)
(gr, gi) = tab[idx]
p_i = in_i*gr - in_q*gi ;  p_q = in_i*gi + in_q*gr
out = sat16((p + 8192) >>> 14)                   (arithmetisch, abrunden; sat16 begrenzt auf -32768 … 32767)
```

- `en = 1`: `out_stb` kommt eine feste Zahl Takte `LAT` (localparam, höchstens 10) nach `in_stb`; der Baustein nimmt
  jeden Takt einen Wert an (durchgehende Pipeline). `en = 0`: `out_stb/out_i/out_q = in_stb/in_i/in_q` kombinatorisch;
  die Pipeline läuft dabei leer, `sat` bleibt 0. Wechsel von `en` nur, wenn kein Wert unterwegs ist (das Programm
  schaltet vor dem Senden).
- Tabelle: 512 × 32 bit als Blockspeicher (1 RAMB18), Schreiben vom Bus, Lesen in der Pipeline; Inhalt nach dem Laden
  des Bitstroms: alle Worte 16384 / 0 (Einheit).
- Ressourcen: **höchstens 130 LUT** im Baustein (es sind bis zur 60-%-Grenze der Bauprüfung nur 206 LUT frei),
  1 RAMB18, höchstens 6 DSP48. Addierer in die DSP-Blöcke legen (`(* use_dsp = "yes" *)`), Verzögerungen als
  Flipflops (`(* shreg_extract = "no" *)`, SRL zählen als LUT).
- Fallstrick aus C4q: Vivado zog das Ausgangsregister der Tafel in die Multiplizierer und baute die Tafel als LUT-RAM
  („Infeasible attribute ram_style = block"). Abhilfe dort: `(* dont_touch = "true" *)` am Leseregister.

## 3 Register

- Fenster **VORVERZ**, Byte-Offset `0x05000`, Größe `0x1000` (`xb_addr[15:10] == 6'd5`), wie SPITZE:
  Worte 0 … 511 (`xb_addr[9] == 0`): Tabelle, nur schreiben, lesen gibt 0.
  Steuerwort `0x05800` (`xb_addr[9] == 1`): schreiben `[0]` = en, jedes Schreiben löscht `sat`;
  lesen `{30'd0, sat, en}`.
- `FEATURES` Bit 12 = Vorverzerrung: `0x1F9B` mit `HNAP_DBG`, `0x1F83` ohne. `VERSION` bleibt.
- `fpga_ng/sw/hnap_regs.h` (erzeugt): `HNAP_WIN_VORVERZ_OFFSET 0x05000u`, `HNAP_FEATURES_VORVERZ_MASK 0x00001000u`.

## 4 Einbau

- `ng_core.v`: Ports `vv_en`, `vv_tab_we`, `vv_tab_addr[8:0]`, `vv_tab_data[31:0]`, `vv_sat_clr`, Eingang `vv_sat`;
  Fenster `sel_vv`, eigenes Quittungsregister, `sel_gap` ohne `sel_vv`.
- `ng_top.v`: Instanz `u_vorverz` hinter `u_spitze`; `vv_stb/vv_i/vv_q` ersetzen `sp_stb/sp_i/sp_q` an Marken,
  `tx_skip_r`, `txf_wr`, `wr_data`.
- Bau und Prüfung wie C4q: `fpga_ng/board/scripts/build_hw.tcl`, `fpga_ng/tb/ap41/run_ap41.py` (Baustein in die
  Liste, Schalter für eingefrorene ältere Stände), `fpga_ng/tb/ap41/ap41_check.py` (`FEATURES`-Soll, Summen
  RAMB18 22, DSP 54 + n, RAMB36 unverändert 67).
- Mit `en = 0` muss jede vorhandene Prüfung von `ng_top` dasselbe liefern wie vorher.

## 5 Tabellendatei und Programm

`/etc/hnap_ng/vorverz.tab` (Text):

```
# vorverz 1 tx_db=-15.0 ziel_db=-0.54 bis_db=7.2 anschlag_db=9.4 datum=2026-12-04T01:10
16384 0
…                 genau 512 Zeilen "gr gi" (dezimal, s16), Zeile k = Tabellenwort k
```

`hnap_ng` / `hnap_ng_mac` (`fpga_ng/sw/hnap_ng_main.c`), Option `--vorverz DATEI`, Muster `spitze_laden`:

- Bitstrom ohne `FEATURES[12]`, Datei fehlt oder ist fehlerhaft (Kopf, nicht genau 512 Zeilen, Wert außerhalb s16),
  oder `tx_db` der Datei weicht um mehr als 0,05 dB vom eingestellten Sendepegel (`-t`) ab: Vorverzerrung bleibt aus,
  eine Zeile sagt warum, das Programm läuft weiter.
- Laden: Steuerwort 0, 512 Worte `(gr << 16) | (gi & 0xFFFF)`, Steuerwort 1; nach dem Start des Senders wie bei der
  Spitzenbegrenzung.
- Zeilen: beim Start `[NG BS] Vorverzerrung ein: tx_db -15.0, Ziel -0.54 dB, Tabelle vom 2026-12-04T01:10` bzw.
  `[NG BS] Vorverzerrung aus: <Grund>` (UE: `[NG UE]`); alle 10 s neben der Spitze-Zeile
  `[BS] Vorverz: ein, Anschlag 0` (`Anschlag` = `sat` seit der letzten Zeile; nach dem Lesen mit Steuerwort 1 löschen).

## 6 Kennlinie, Tabellenrechnung, Weboberfläche

`/etc/hnap_ng/kennlinie.txt` (Text, das sind die Kalibrierdaten):

```
# kennlinie 1 datum=2026-12-04T01:10 quelle=rtl-stick
# ansteuerung_db verstaerkung_db phase_grad
-27.5 0.00 0.00
…
```

`ansteuerung_db` = Sendepegel (`TX_DB`) bei der Messung + Betrag in dB über dem Effektivwert des voll belegten Signals;
Verstärkung und Phase gegen kleine Ansteuerung. Gültig: mindestens 8 Punkte, aufsteigend, Spanne mindestens 10 dB,
|Verstärkung| ≤ 6 dB, |Phase| ≤ 30 Grad. Beispiel aus der Messung: `ng/funk/pa/ergebnis/kennlinie_bs_m15.txt`.

`ng/web/vorverz_tab.py` (nur Standardbibliothek, läuft auf dem Board und am PC; einzige Stelle der Rechnung):

- Betrag `a` (Einheiten des Wandlers) ↔ Ansteuerung `d = TX_DB + 20·log10(a / 8196)`.
- Endstufe `G(d)`: Verstärkung (dB) und Phase linear über `d` zwischen den Punkten; unter dem ersten Punkt dessen
  Werte; über dem letzten Punkt `d_max` bleibt der Ausgangsbetrag stehen (Sättigung). `aus(a) = |G|·a`, monoton gemacht.
- Ziel `g`: gleiche mittlere Ausgangsleistung für einen Betrag mit Rayleigh-Verteilung und Effektivwert 8196
  (numerisch über 0 … 4,5·8196): `g² = E[aus(a)²] / E[a²]`.
- Tabellenwort k: `a_k = sqrt((k + 0,5)·2^21)`; gesucht `a_u` mit `aus(a_u) = g·a_k`, höchstens der Betrag von
  `d_max` und höchstens 32000; `gr + j·gi = (a_u / a_k)·exp(−j·Phase(G bei a_u))`, mal 16384, gerundet, auf s16
  begrenzt.
- Kenngrößen: `ziel_db` = 20·log10(g); `anschlag_db` = `d_max − TX_DB`; `bis_db` = 20·log10(aus(a_lim) / (g·8196)) mit
  `a_lim` = min(Betrag von `d_max`, 32000) (bis dahin wird voll ausgeglichen). Ungültig (keine Tabelle, Grund als
  Text), wenn `anschlag_db < 6`.
- Vergleichswerte für `kennlinie_bs_m15.txt` mit `TX_DB = −15`: `ziel_db` −0,54 ± 0,05, `bis_db` 7,2 ± 0,15,
  `anschlag_db` 9,4.

Weboberfläche (`ng/web/hnap_web.py`, `index.html`, `hnap_modus.sh`), Muster `SPITZE_DB10`:

- Einstellung `VORVERZ` (0/1, beide Rollen, Vorgabe 0) in `/etc/hnap_ng/hnap.conf`; `hnap_modus.sh` gibt bei
  `VORVERZ=1` und vorhandener Datei `--vorverz /etc/hnap_ng/vorverz.tab` mit.
- `GET /api/kennlinie` → `{vorhanden, datum, quelle, punkte: [[d, g, p], …], tabelle: {gueltig, grund, tx_db, ziel_db,
  bis_db, anschlag_db}}`. `POST /api/kennlinie` mit `{"text": "<Inhalt wie die Datei>"}` prüft, speichert, rechnet
  `vorverz.tab` für den eingestellten `TX_DB` und antwortet `{ok, fehler, tabelle}`; mit `{"loeschen": true}`
  entfernt es beide Dateien. Schreibschutz wie bei den anderen POST-Wegen.
- Bei jedem Speichern der Einstellungen wird `vorverz.tab` neu gerechnet (der Sendepegel kann sich geändert haben);
  ohne gültige Tabelle wird die Datei entfernt.
- Kachel „Vorverzerrung": Stand aus den Programmzeilen (ein / aus mit Grund, Anschlag), Kennlinie (Datum, Quelle,
  Zahl der Punkte), Tabelle (gilt für `TX_DB`, Ziel, voll ausgeglichen bis, Anschlag bei), Schalter `VORVERZ`,
  Textfeld und Dateiauswahl „Kennlinie laden", Knopf „Kennlinie löschen".

## 7 Kalibrieren vom PC

`ng/funk/pa/pa_kalibrieren.sh [BOARD-ADRESSE]` (Vorgabe BS 192.168.2.156), ein Befehl:
Einstellungen lesen, `VORVERZ=0` und `SPITZE_DB10=0` setzen und übernehmen (die Messung braucht die blanke Endstufe),
warten bis angemeldet, `pa_messen.sh` mit Stick-Verstärkung `0,7 − TX_DB`, Ergebnis mit
`pa_kennlinie.py kennlinie ERGEBNIS.txt TX_DB` in das Format aus §6 bringen, per `POST /api/kennlinie` laden,
vorherige Werte von `VORVERZ` und `SPITZE_DB10` zurücksetzen und übernehmen, Kenngrößen der Tabelle drucken.
Das Skript stellt keinen Sendepegel.
