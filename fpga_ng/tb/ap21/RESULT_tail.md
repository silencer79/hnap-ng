## 8. Synthese (informativ, kein Kriterium)

`make -C tb/ap21 synth` (Vivado 2022.2, out-of-context, xc7z020clg400-1, 10 ns, nur Synthese; Datei
`synth_result.txt`, wird von `make all` nicht neu erzeugt):

| Einheit | LUT | FF | DSP48E1 | RAMB36 | RAMB18 | WNS-Schätzung |
|---|---:|---:|---:|---:|---:|---:|
| `hnap_ofdm_tx` gesamt (hierarchischer Bericht) | 757 (12 SRL) | 609 | 4 | 1 | 2 | +2,245 ns |
| davon `hnap_fft64` (27, invers, 18) | 440 | 355 | 4 | 1 | 0 | |
| davon Steuerung, Wandlung, Symbolpuffer | 258 | 246 | 0 | 0 | 1 | |
| davon `hnap_preamble_rom` | 41 | 0 | 0 | 0 | 1 | |
| davon `hnap_mseq` | 18 | 8 | 0 | 0 | 0 | |

Der engste Pfad liegt in `hnap_fft64` (gleicher Wert wie AP-14). `hnap_preamble_rom` allein: 9 LUT, 1 RAMB18.

## 9. Schnittstelle (Kurzfassung; vollständig in `docs/abweichungen/ap21.md` A1–A3)

- Auftrag (VR): `job_valid/job_ready, job_ent[11:0], job_send, job_cells`; der Auftrag für Symbol p + 1 wird in
  Periode p angenommen (frühestens im `tb_stb`-Takt mit `sym_start` von p) und ist 553 + (Takte bis `cell_end`)
  Takte später fertig (`sym_rdy`).
- Zellen (V, N1): `cell_valid, cell_bin[5:0], cell_i/q[19:0]` s20.8, **plus `cell_end`** (= `hnap_mapper.sym_done`
  von AP-20); Reihenfolge beliebig; ungültige Zellen → `err_cell`.
- Ausgabe: `tx_stb` 3 Takte nach `tb_stb`, `tx_i/q` s16, `tx_sat` (Sättigungsmarke des Abtastwerts), `tx_n`.
- Fehler: `err_underrun` (→ `ERR_STATUS.budget`), `err_cell`, `err_fft_ovf` (nicht erreichbar).

## 10. Herkunft der Sollwerte (keine Prüfung gegen sich selbst)

- Ebene A: `ref/vectors/<satz>/s6_ifft_in.txt` (`round(·8196·256)`), `s7_time_i16.txt`, Kopfzeilen `type`/`pn_reset`.
- Ebene B: `model/hnap_fxp/tx.py` (`run_set`, `OfdmTx`, FMT_M1) – ohne Änderung aufgerufen; für den
  Übersteuerungssatz ist nur das Konstellations-ROM des Formats durch die Identität ersetzt.
- C-Cast: `ap21_ccast.c`, mit gcc übersetzt, auf den IFFT-Ausgangswerten des RTL.
- Stimulus: Zellen aus `s5_map_freq.txt` (C) über `tables/const_*.txt` (C) und das Mapper-ROM
  `rtl/rom/const_*_s20p8.hex` (bis Stufe 3: `tb/apm1/rom_request/`, Datenworte bitgleich, `tb/ap01` K12d); Aufträge aus `rtl/rom/symtab_v1.hex`. `ap21_prep.py` prüft beim Erzeugen,
  dass jede Zelle des Models aus der C-Datei kommt.
- Die Testbench schreibt nur Dateien; bewertet werden Dateivergleiche (`ap21_check.py`, `cmp`) und Exit-Codes.

## 11. OFFEN

1. **ROM-Ablage (ARCH §17 W1):** ~~`twiddle64_tx_s20p18.hex` liegt weiter in `tb/apm1/rom_request/`~~ **[Stufe 4]
   erledigt:** `tools/gen_roms.py` erzeugt das ROM nach `rtl/rom/` (Datenworte bitgleich, `tb/ap01` K12); dieser Lauf
   bindet es von dort über `TW_FILE` ein. Das Board-Build-Skript trägt `rtl/rom/*.hex` als Memory Files ein.
2. **Naht zu AP-20/AP-22:** `cell_end` ist eine Ergänzung zu ARCH §6.8 N1 (dort nicht genannt). Der derzeitige Kopf
   von `rtl/hnap_mapper.v` (AP-20, gleichzeitig in Arbeit) nennt `sym_done` als `cell_end`; gegeneinander simuliert
   sind die beiden Module nicht – das ist AP-22.
3. **Zuordnung Auftrag → Symbol** nur über die Symbolperiode (A2). Bietet `hnap_tx_ctl` einen Auftrag vor dem
   `sym_start` der Periode an, in der er gelten soll, wird er ein Symbol zu früh gesendet. Eine Prüfung mit
   Symbolnummer im Auftrag gibt es nicht; AP-22 muss den Vertrag einhalten und prüfen.
4. **PN nach einem verworfenen Auftrag** (A2): verbraucht wie bei einem gesendeten Symbol. Die Referenz hat keinen
   solchen Fall; ob die Gegenstelle danach die richtige Pilot-Phase erwartet, hängt davon ab, dass der Empfänger die
   PN je Symbol fortschaltet (UE-Empfänger: ja, er sieht ein Pilot-Symbol mit falschen Werten nur als Störung).
5. **Pegelbezug am Gerät:** die PL gibt I16 = 8196·x aus wie die Referenz; was der AD9361 daraus macht (nur
   `[15:4]` wirkt, ARCH §4.4) und der Pegel nach `hnap_rate_tx` (`RATE_SHIFT.tx`) sind nicht Teil dieses Pakets.
6. **Ebene-A-Vergleich der Präambelsymbole in `s6`:** entfällt, weil die PL Präambeln ohne IFFT aus der I16-Tabelle
   sendet (ARCH §6.4); sie sind in `s7` exakt verglichen (K5).
