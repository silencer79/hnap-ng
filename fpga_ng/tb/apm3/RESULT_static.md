## C. Befunde und Ursachen

### C1. R-Schwelle 1e-3 bei negativem CFO nur im Vergleichsmodus gehalten

- Im Vorgabemodus des Models (= Vorgabe für die PL) weicht `R` in den sieben Sätzen `dlch_mcs*_cfon` (CFO −0,04)
  um bis zu 1,66e-3 von der Referenz ab (Tabelle B2, Spalte „max ΔR rel“). Die Schwelle 1e-3 hält dort **nicht**.
- Ursache ist ein Artefakt der Referenz, nicht des Models: `nco_crcf_constrain` legt negative Frequenzworte auf ein
  256-LSB-Raster (D04 §4.12). Der Referenz-NCO läuft dadurch mit einer um bis zu 1,9e-7 rad/Abtastwert anderen
  Frequenz als `nu_hat`; im S1-Fenster kippen einzelne Indizes der 1024er-Sinustabelle (Schritt 6,1e-3 rad), und die
  Glättung verstärkt das an den Randträgern.
- Nachweis: mit dem Model-Schalter `cfo_raster` (bildet genau dieses Raster nach) sinkt die Abweichung in denselben
  Sätzen auf 7,1e-5. Der Schalter ist nur für den Vergleich da; ARCH §6.3 schließt die Nachbildung in der PL aus.
- Alle anderen Größen sind im Vorgabemodus gemessen: Sync-Indizes, `nu_hat`, EVM, Bytes und PER sind davon nicht
  betroffen (alle 3374 + 16 870 Slots unter Kanal fehlerfrei).
- **Neufestlegung vor AP-24…26 (Vorschlag):** `R` gegen die Referenz bei negativem CFO nur im Vergleichsmodus
  prüfen, oder die Schwelle für diesen Fall auf 2e-3 setzen. Für HDL gegen Model (Ebene B) ist das ohne Belang.

### C2. CFO-Feinphase war nötig

Mit der CORDIC-Phase s18 allein (`dtheta = phase << 9`) lag `nu_hat` bis 6,06e-7 rad/Abtastwert neben der Referenz –
innerhalb der Schwelle 1e-4, aber `R` verfehlte 1e-3 in 4 von 1054 synctest-Läufen (gemessen 1,236e-3, Randträger,
gleiche Ursache wie C1). Mit sechs Quadrierstufen und einem zweiten CORDIC-Lauf (Auflösung 2π/2^24) sind es 2,2e-8
und 5,8e-4. Der Abstand zur Schwelle bleibt klein (Faktor 1,7); er hängt davon ab, ob ein Tabellenindex kippt.

### C3. ±π bei tau'

Die CORDIC-Phase bildet +π auf −2^17 ab, `atan2` der Referenz liefert bei Imaginärteil ≥ 0 +π. Ohne Sonderregel
lag der erste S1-Versuch in 6 von 1054 Läufen (Vorlauf ≡ 41 mod 64) 32 Abtastwerte später als in der Referenz; der
Akzeptanzindex war trotzdem gleich, aber ein Lauf der SEEK-Raster-Prüfung wich ab. Regel im Model: Phase = −2^17 und
Imaginärteil ≥ 0 → round(tau') = +16. Danach 1054/1054 Ereignisfolgen identisch.

### C4. Was die Messung nicht abdeckt

- Kein Satz mit Mehrwegekanal: die Pfade „Phasenrest > ±π“ (`sp > 0`) und starke Betragsdynamik in `chest.py`
  sind nur durch die Formeln, nicht durch Vektoren geprüft.
- Die Pfade `rach_timing < 0` (verworfen) und `rach_timing` = Vielfaches von 68 (Referenz bleibt hängen) sind
  nachgebildet, aber in keinem Satz ausgelöst. Ein zweiter Nutzer kommt in keinem Satz vor.
- Exakte Halbwerte von tau' (Phase ≡ 4096 mod 8192) rundet die Referenz je nach Float-Rauschen; in den Vektoren
  kommt keiner vor.
- UE-Seite der Schleifen-Sätze (`a0 → a4`): nur Sync und Kanalschätzung verglichen, nicht die Bytes.
- Pilot-Abstand im Regler: in den Vektoren treten 1, 2, 3, 4 auf (UE) bzw. 2 (BS).

## D. OFFEN

1. Neufestlegung der R-Schwelle bei negativem CFO (C1) – Entscheidung vor AP-24…26.
2. `hnap_rx_load` (AP-19) braucht zwei Ergänzungen gegenüber `ringbuf.load`: Blocknormierung und „roh vor
   `mix_from`“ (docs/abweichungen/apm3.md §2). `ringbuf.py` ist unverändert.
3. ARCH §6.1 nachziehen: FFT-Ausgang mit Blockexponent, Schwellen als u21.16, `p0`/`p1` s24, `rexp` s7
   (docs/abweichungen/apm3.md §7).
4. Taktbedarf der neuen Rechenwege ist nur geschätzt (≈ 3500 Takte je Symbol), nicht simuliert.
5. Vektoren mit Mehrwegekanal und mit zwei Nutzern fehlen (AP-H1-Erweiterung).
