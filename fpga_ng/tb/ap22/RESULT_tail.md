## 7. Lieferumfang

| Datei | Inhalt |
|---|---|
| `rtl/hnap_tx_ctl.v` | Ablaufsteuerung der Sendekette: Latch-Punkte (BS je Subframe, UE je Slot/ULCTRL), Sendeentscheidung je Kanal (DLCTRL-Zuweisung, Deskriptor, `tx_enable`, Epoche/`tx_pend`, `send_ra`), Coder-FIFO mit Bereichsverwaltung des Bitspeichers (Bankregel), Symbol- und Mapper-Aufträge, Antwort auf die PTT-Vorschau, `tx_quiet`, `ue_ra_done`, Fehlervektor |
| `rtl/hnap_tx_top.v` | Zusammenbau: `hnap_tx_ctl` + Sende-Symboltabelle + `hnap_tx_coder` + `hnap_mapper` + `hnap_ofdm_tx` + `hnap_ptt`; Ports an Zeitbasis, `hnap_axil_regs`, `hnap_ilv_rom`, `hnap_rate_tx` |
| `tb/ap22/tb_ap22.v` | Testbench: Zeitbasis, Registerblock (AXI-BFM), Interleaver-ROM, `hnap_tx_top`; spielt die Software (Interrupt-Schleife) und am UE den DLCTRL-Dekoder; schreibt Abtastwerte, IFFT-Eingang, Aufträge, Latch-Punkte, Coder-Aufträge, Registerprotokoll |
| `tb/ap22/ap22_prep.py` | Szenarien (`dl:<satz>`, `ul:ul_mix`, `rach:ul_rach`, `sat`, `fault`), Software-Befehle, DLCTRL-Liste, Sollwerte (Ebene A aus `ref/vectors`, Ebene B aus `model/hnap_fxp/tx.py`), Eingaben für den C-Empfänger; Gegenproben am Stimulus (`--neg`) |
| `tb/ap22/ap22_check.py` | Vergleich je Symbol (zählt nur), C-Empfänger `hnap_vecdump inject` auf den HDL-Abtastwerten |
| `tb/ap22/run_ap22.py`, `Makefile` | Ablauf, Gegenproben, Mutanten, Bewertung, dieses Protokoll |
| `tb/ap22/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese (`make -C tb/ap22 synth`) |
| `docs/abweichungen/ap22.md` | Schnittstelle, Verdrahtung für `hnap_top`, Festlegungen F1…F6, Offenes |

Fremde Dateien wurden nicht geändert (nur gelesen bzw. instanziiert).

## 8. Szenarien

| Szenario | Rolle | Strom (K = Subframe der Sendezeitbasis) | geprüft |
|---|---|---|---|
| `dl_mix`, `dl_mcs0…6` | BS | K 0…7 Anlauf (`tx_enable = 0`), Vektor-Subframe i = K 8 + i; `dl_mix` zusätzlich X1 = K 24 ohne COMMIT, X2 = K 25 mit Inhalt von Subframe 1, X3 = K 26 mit COMMIT nach dem Latch-Punkt | K1–K6, K9–K12 |
| `ul_mix` | UE | K 1 Zuweisung + COMMIT **vor** der Epoche; K 2 nur Slot 0 zugewiesen + COMMIT, die Software setzt die Epoche (−13 Abtastwerte) in TX-Symbol 60 von K 1, also kurz vor dem Latch-Punkt von Slot 0, der damit bei `epoch_valid = 1`, aber `tx_pend = 1` liegt; Vektor-Subframe i = K 8 + i; K 24 ohne Zuweisung, K 25 DLCTRL mit CRC-Fehler, K 26 nur COMMIT (Deskriptoren verbraucht), K 27 Zuweisung ohne COMMIT | K1–K4, K7–K12 |
| `ul_rach` | UE | Epoche bei K 4; `send_ra` beim DLCTRL-Interrupt von K 16 (Frame 2, Subframe 0); K 8 und K 24 (Subframe 0 ohne `send_ra`) | K1–K4, K7–K9 |
| `sat` | BS | K 8, 9: Datenslot 0 MCS 6 mit Nutzdaten 0x00 (256-QAM-Ecke in allen Zellen, x[0] > 32 767); K 9 mit `COMPAT.tx_wrap = 1` | K2, K9, K14 |
| `fault` | BS | `LATCH_LEAD = 1` (Fehlkonfiguration) in K 8, 9; `tx_enable = 0` in K 10, 11, `LATCH_LEAD = 2`; K 12, 13 normal; in K 13 `LATCH_LEAD = 3` während des Sendens (Latch-Punkt von K 14 fällt aus); K 15 normal | K2, K9, K14 |

## 9. Herkunft der Sollwerte (keine Prüfung gegen sich selbst)

- **Ebene A:** `ref/vectors/<satz>/s6_ifft_in.txt` (gerundet `round(s6·8196·256)`, Format s20.8) gegen den
  beobachteten Eingang der IFFT (`u_top.u_ofdm.u_fft.in_*`); `s7_time_i16.txt` gegen die Abtastwerte. Altzellen-Maske
  von `ul_mix` unabhängig aus den Vektoren (C-Wert an einem Bin, den das Model nicht belegt; 53 Bins in 22 Symbolen,
  gleich AP-M1 K5, AP-20, AP-21); `unwritten`-Symbole von `ul_rach` maskiert.
- **Ebene B:** `model/hnap_fxp/tx.py` (`run_set` für das Vektorfenster; für Anlauf, X1…X3, `sat`, `fault` die
  Model-Funktionen `encode_channel`/`place`/`OfdmTx.symbol` mit fortgesetztem PN-Zustand). Die Testbench enthält weder
  Coder noch IFFT; sie schreibt Dateien, bewertet werden Dateivergleiche und Exit-Codes.
- **C-Empfänger:** `ref/build/harness/hnap_vecdump inject` (AP-H1, unverändert) mit `dl_assign.txt` (MCS je Slot) und
  `s1_fecin_bytes.txt` (Soll-Nutzdaten) des Satzes; für X1…X3 verlängerte Dateien aus denselben Quellen.
- **Register:** Sollwerte aus ARCH §8.2/§8.4 (Bitlagen `rtl/hnap_regs.yaml`), je Szenario festgelegt.

## 10. Einordnung

- **K4 und das eine Symbol mit 81 Abtastwerten am UE:** In `ul_mix` (K 1, Symbol 60) und `ul_rach` (K 3, Symbol 32)
  ist genau ein Symbol 81 statt 68 Abtastwerte lang. Das ist die Übernahme der Epochenkorrektur (−13 Abtastwerte) in den Sendezähler, die
  ARCH §5.2/AP-16 ausdrücklich im **sendefreien** Symbol vorschreibt („d < 0 verlängert das gerade beendete
  Symbol“); es liegt vor dem ersten Senden (`ue_go = 0`), alle 81 Werte sind 0. Ab der Freigabe der Sendezeitbasis
  hat jedes Symbol 68 Abtastwerte, an der BS jedes Symbol ab dem Start. Die Prüfung verlangt genau diesen einen Fall
  (Sprungzähler der Zeitbasis = 1, außerhalb des Vektorfensters, nur Nullwerte).
- **Gefundener und behobener Fehler (Mutant M4/M16):** im ersten vollständigen Lauf erkannte der Mutationstest nicht,
  dass `tx_pend` in der UE-Freigabe fehlt, weil kein Latch-Punkt zwischen Epoche und Übernahme lag. Nach Anpassung
  des Szenarios (Epoche unmittelbar vor dem Latch-Punkt von Slot 0 in K 2) sendete das RTL selbst dort: `epoch_valid`
  steigt bis zu 33 Takte, bevor `hnap_timebase` den neuen Sollversatz und damit `tx_pend` bildet. Behoben (F7 in
  `docs/abweichungen/ap22.md`); beide Mutanten werden jetzt erkannt.
- **Pilot-PN beim Sendebeginn:** `s6` ist auch in den Symbolen 0…58 von Vektor-Subframe 0 exakt: die Sendung beginnt
  mit `tx_enable` an Vektor-Subframe 0, die PN steht dort (wie in der Referenz nach dem Start) auf dem Startwert. Nach
  einer Sendepause beginnt sie mit dem ersten gesendeten Symbol neu (Festlegung F2, `docs/abweichungen/ap22.md`;
  geprüft in `fault`, K 12 und 15, Mutant M1).
- **`hnap_rate_tx` nicht im Aufbau:** verglichen wird `tx_i/tx_q` bei 256 kS/s (Ausgang von `hnap_tx_top`). Damit gilt
  der Strobe-Vertrag mit 128 Takten je Abtastwert (Ratenwandler bräuchten 160, ARCH §6.2).

## 11. Synthese (informativ, nicht Teil von `make all`)

`make -C tb/ap22 synth` (Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, Takt 10 ns, nur
Synthese; Ergebnis `synth_result.txt`, Berichte `build_synth/`):

| Modul | LUT (davon LUTRAM/SRL) | FF | DSP | RAMB36 / RAMB18 | Latches | WNS / WHS |
|---|---:|---:|---:|---|---:|---|
| `hnap_tx_top` gesamt | 1 651 (96 / 12) | 1 256 | 4 | 1 / 5 | 0 | +2,245 / +0,252 ns |
| davon `hnap_tx_ctl` | 357 | 311 | 0 | – | 0 | – |
| davon `hnap_ofdm_tx` (mit `hnap_fft64`) | 764 | 608 | 4 | 1 / 2 | 0 | – |
| davon `hnap_tx_coder` / `hnap_mapper` | 148 / 146 | 158 / 106 | 0 | – / 1 + 2 | 0 | – |
| davon `hnap_symtab` (Sende-Instanz) / `hnap_ptt` | 162 / 60 | 37 / 36 | 0 | – | 0 | – |
| `hnap_tx_ctl` allein | 374 | 358 | 0 | – | 0 | +3,063 / +0,252 ns |

Der engste Pfad liegt wie in AP-21 in `hnap_fft64`. ARCH §7 schätzt „TX: Coder, Mapper, `hnap_ofdm_tx`, ROMs“ auf
1 100 LUT / 1 200 FF / 0 DSP / 2 RAMB36 plus die IFFT in der Zeile `hnap_fft64` und `hnap_tx_ctl` in der Gruppe
„Zeitbasis, Symboltabelle, PTT, `tx_ctl`, `slotctl`“ (1 500 LUT, davon `hnap_timebase` allein 1 054).

## 12. OFFEN

1. **ROM-Dateien s20.8/s20.18** (ARCH §17 W1): ~~zeigen bis zur Aufnahme nach `rtl/rom/` auf `tb/apm1/rom_request/`~~
   **[Stufe 4] erledigt:** `tools/gen_roms.py` erzeugt sie nach `rtl/rom/` (bitgleich, `tb/ap01` K12); `CROM_DIR` zeigt
   jetzt auf `rtl/rom/`.
2. **`COMPAT.ue_no_clear`** nicht umgesetzt (ARCH §6.4); `ul_mix` nur außerhalb der Maske gleich.
3. **Zwei ULCTRL im selben Subframe** mit einem Register `UE_ULCTRL` (AP-20 OFFEN 3): nur der passende wird gesendet;
   Entscheidung AP-31/AP-50.
4. **DLCTRL-Quelle** ist in der Testbench nachgebildet (AP-23/27 liefern sie); der Zeitabstand DLCTRL → erster
   UL-Latch-Punkt (≈ 28 Symbole) ist nicht am echten Dekoder gemessen.
5. **`CTRL.tx_enable`**, PN-Neubeginn beim Sendebeginn, Verbrauch der BS-Freigabe und die Auswertung der UE-Freigabe
   je `tb_stb` sind Festlegungen dieses Pakets (F1–F3, F7), im Konsolidierungsschritt in ARCH §8.2/§6.4/§6.8 N11
   nachzuziehen; ebenso `hnap_ptt` in `hnap_tx_top`.
6. Synthese nur außerhalb des Kontexts, nicht platziert (AP-41).
