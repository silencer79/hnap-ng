"""
result_md.py - schreibt tb/apm2/RESULT.md aus den Messwerten von run.py (AP-M2).
Der feste Text (Befunde, Abweichungen, OFFEN) steht hier; alle Zahlen kommen aus dem Lauf.
"""
import datetime
import platform
import re
import subprocess


def esc(t):
    """Senkrechte Striche in Tabellenzellen maskieren (auch innerhalb von Code-Spannen)."""
    return re.sub(r'(?<!\\)\|', r'\\|', t)

PLAN_MAP = [
    ('P1', '`r3 → r4` und `b3 → b4` bytegleich (alle Datensätze)', ['K1', 'K1c']),
    ('P2', '`r2 → r3` (Deinterleaver) exakt', ['K2']),
    ('P3', '`r1 → r2`: QPSK exakt, QAM `|Δ| ≤ 1 LSB` mit Eingangsquantisierung s16.13', ['K3']),
    ('P4', 'letzte `bps` Positionen je Slot = 127 im Vergleichsmodus (D09 §7.3)', ['K4', 'K4b']),
    ('P5', 'ohne Vergleichsmodus dekodierte Bytes weiterhin gleich', ['K5']),
    ('P6', 'nach AP-H1 zusätzlich Stress- und Demapper-Vektoren (PLAN, Vektorquelle)', ['K7', 'K8', 'K9']),
]
EXTRA = ['T', 'K6', 'K10', 'N', 'E']


def _ver(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()[0].strip()
    except Exception:
        return '?'


def write(fn, crit, info, dt):
    by = {c[0]: c for c in crit}
    nfail = sum(1 for c in crit if not c[2])
    o = []
    w = o.append
    w('# AP-M2 Festkomma-Golden-Model Empfangs-Backend – Ergebnisprotokoll')
    w('')
    w('Stand: %s. Lauf: `make -C tb/apm2 all` → **Exit-Code %d** (%d Prüfpunkte, %d erfüllt, %d nicht erfüllt; Laufzeit %.0f s).'
      % (datetime.date.today().isoformat(), 1 if nfail else 0, len(crit), len(crit) - nfail, nfail, dt))
    w('Werkzeuge: Python %s, numpy %s (nur `viterbi.decode_batch` und die Testbench), %s; liquid-dsp/libfec aus `ref/prefix` '
      '(nur für das Vergleichsprogramm `build/demap_ref`).' % (platform.python_version(), __import__('numpy').__version__, _ver(['gcc', '--version'])))
    w('')
    w('Messwerte maschinenlesbar: `tb/apm2/build/criteria.txt`, Protokoll des Laufs: `tb/apm2/build/run.log`.')
    w('Festlegungen, Präzisierungen und Messreihe zur Wortbreite: `docs/abweichungen/apm2.md`.')
    w('')
    w('AP-M2 hat kein RTL; die Regeln 4–6 aus PLAN §1 (drei Lint-Stufen, Strobe-Vertrag, Budget-Assertions) sind nicht anwendbar.')
    w('Erwartungswerte stammen ausschließlich aus der C-Referenz (Vektoren `ref/vectors`, `ref/vectors_ext`, `ref/liquid_dump`, '
      'unveränderte Bibliothek über `demap_ref`). Wo zwei Rechenwege des Models verglichen werden (Python/C, skalar/numpy, '
      'Tabelle/Tauschdurchgänge), ist jeder zusätzlich gegen die Referenz geprüft.')
    w('')
    w('## Abnahmekriterien (PLAN §3, AP-M2)')
    w('')
    w('| PLAN | Kriterium | Prüfpunkt | Ergebnis | Messwert |')
    w('|---|---|---|---|---|')
    for pid, ptext, ids in PLAN_MAP:
        for j, cid in enumerate(ids):
            c = by.get(cid)
            if c is None:
                w('| %s | %s | %s | **nicht geprüft** | – |' % (pid if j == 0 else '', ptext if j == 0 else '', cid))
                continue
            w('| %s | %s | %s %s | **%s** | %s |' % (pid if j == 0 else '', esc(ptext) if j == 0 else '', cid, esc(c[1]), 'erfüllt' if c[2] else 'NICHT erfüllt', esc(c[3])))
    w('')
    w('### Zusätzliche Prüfpunkte (gehen in den Exit-Code ein)')
    w('')
    w('| Prüfpunkt | Ergebnis | Messwert |')
    w('|---|---|---|')
    for cid in EXTRA:
        c = by.get(cid)
        if c:
            w('| %s %s | **%s** | %s |' % (cid, esc(c[1]), 'erfüllt' if c[2] else 'NICHT erfüllt', esc(c[3])))
    w('')
    w('### Einzelmessungen ohne eigenes Kriterium')
    w('')
    for text, meas in info:
        w('- %s: %s' % (text, meas))
    w('')
    w(STATIC)
    with open(fn, 'w') as f:
        f.write('\n'.join(o))


STATIC = r'''## Befunde

**B1 – Basisvektoren tragen an den ungeschriebenen Softbit-Positionen nicht durchgehend 127 (Widerspruch zu D09 §7.3).**
Die Referenz bricht den Demapper ab, sobald `written + bps >= Pufferlänge` (`H/phy/phy_common.c:184`); die Positionen ab
`W = bps · ceil((Pufferlänge − bps)/bps)` bleiben uninitialisiert. In `ref/vectors` steht dort nur bei großen Puffern 127
(M_PERTURB), bei kleinen alter Heap-Inhalt (glibc-tcache; schon von AP-H1 als OFFEN 1/2 gemeldet). Zahlen: Prüfpunkt K4.
Folge für die Prüfung von P3/P4: gegen die Basisvektoren wird an allen **geschriebenen** Positionen verglichen (K3), die
ungeschriebenen werden gezählt statt verglichen (K4). Der vollständige Vergleich **ohne Maske** läuft gegen die
`inject`-Sätze aus AP-H1 (K4b), deren Zellen (`r1`/`b1`) bytegleich zur Basis sind und die dort definiert 127 tragen.
Das Kriterium ist damit nicht ans Model angepasst: das Model liefert 127, die Abweichung liegt in den Basisvektoren.

**B2 – „Letzte `bps` Positionen“ trifft nicht für alle Kanäle zu.** Genau ist: Positionen `W … Pufferlänge−1`. Das sind
`bps` Stück bei MCS 0, 2, 3, 4, 6 und beim MCS 1 (998–999), aber nur **4 statt 6** bei MCS 5 (3012–3015, so auch PLAN
AP-18); dazu DLCTRL 126–127 und ULCTRL 62–63 (vom Dekoder nicht gelesen). Sync-Info und RACH haben keinen Abbruch.

**B3 – „QPSK exakt“ gilt bei identischem Eingang, nicht gegen einen unquantisierten Float.** Die Ganzzahlformel des Models
ist für alle 65 536 Eingangswerte gleich der Bibliothek (K8, vollständiger Durchlauf beider Komponenten). Gegen Vektoren,
bei denen die Referenz den unquantisierten Float gesehen hat, verschiebt die s16.13-Rundung einen nicht gesättigten
Softbit-Wert um bis zu 0,011 LSB; gelegentlich fällt er über eine Ganzzahlgrenze (K9: Anteil der QPSK-Softbits mit
|Δ| = 1; K10: Anzahl im Satz mit Rauschen). In den Basisvektoren des PLAN (rauschfrei, Softbits gesättigt) tritt das
nicht auf: 0 Abweichungen (K3).

**B4 – QAM: harte Entscheidung kann durch die Eingangsquantisierung kippen.** Liegt der Float-Punkt näher als ein halbes
s16.13-LSB an einer Entscheidungsschwelle, entscheidet das Model für das Nachbarsymbol und benutzt damit eine andere
Nachbarliste als die Referenz; die 1-LSB-Schranke ist für solche Punkte nicht herleitbar. In den Sätzen des PLAN und in
den Sätzen mit Kanal kommt der Fall nicht vor (K3, K10). In den gleichverteilten Demapper-Vektoren aus AP-H1 ist jeder
solche Punkt einzeln als Schwellen-Fall nachgewiesen (K9: Anzahl je Modulation); gemessen bleibt auch dort |Δ| ≤ 1.
Bei identischem Eingang gibt es keinen einzigen Unterschied in der harten Entscheidung (K8).

**B5 – RACH-Zellen fehlen in `b1_bs_rxfreq`.** Die BS legt das RA-Symbol in einen eigenen Puffer (`H/phy/phy_bs.c:35`),
der Harness schreibt ihn nicht heraus. Der RACH-Kanal ist deshalb nur über `b3 → b4` geprüft (K1, K5), nicht `Zellen → b3`.
Der Demapper-Weg ist derselbe wie bei Sync-Info (nur DATA-Träger eines Symbols, kein Abbruch).

**B6 – `vecio.load_cfg` (AP-M1) scheitert an `cfg.txt` der `loop`-Sätze** (Zeile `mcs 6` überschreibt die MCS-Tabelle).
Fremde Datei, nicht geändert; `rx_backend.loop_ul_mcs()` liest die Zeile selbst.

## Lieferumfang

| Datei | Inhalt |
|---|---|
| `model/hnap_fxp/demap.py` | Soft-Demapper QPSK/16/64/256-QAM in Ganzzahlen, Eingang s16.13; `quantize_cell()`; Tabellen-Export |
| `model/hnap_fxp/deint.py` | Soft-Deinterleaver: Tabellenweg `dec[i] = soft[tab[i]]` (normativ) und Nachbildung der vier Tauschdurchgänge |
| `model/hnap_fxp/viterbi.py` | Depunktierung, Block-Viterbi (skalar normativ, numpy-Fassung für viele Blöcke), Längenformeln |
| `model/hnap_fxp/crc.py` | liquid-CRC8/16, Descrambler, CRC-Prüfung, DLCTRL-Auswertung |
| `model/hnap_fxp/rx_backend.py` | Kanaltabelle, Zellenfolge, Vergleichsmodus, Kette Zellen → Bytes, Abläufe UE/BS über einen Vektorsatz, Erwartungsdateien `m1`…`m5` |
| `model/c/vit_ref.c` | `vit_model` als eigenständiges Programm: `decode`, `gen` (Stressblöcke), `selftest` |
| `tb/apm2/run.py`, `result_md.py`, `Makefile` | Testbench, Protokollschreiber |
| `tb/apm2/demap_ref.c` | Vergleichsprogramm: unveränderter liquid-Demapper für s16.13-Zellen (kein Teil des Models) |
| `tb/apm2/sweep_guard.py` | Messreihe Schutzbits (nicht Teil von `make all`) |
| `tb/apm2/rom_request/demap_{th,lvl}_{16,64,256}.hex` | Vorschlag für `rtl/rom` (AP-01/AP-18): Schwellen und Stufenwerte des Demappers |
| `docs/abweichungen/apm2.md` | Festlegungen und Präzisierungen zu ARCH §6.1/§6.6/§11 |

Erwartungsdateien der Ebene B für AP-17/AP-18/AP-23: `python3 model/hnap_fxp/rx_backend.py <satz> <ziel> [--no-compat]`
(Format D09 §8.2, mit `tools/vec2hex.py` wandelbar; Beschreibung in `docs/abweichungen/apm2.md` §6).

## Abweichungen vom PLAN / von ARCH (Details: `docs/abweichungen/apm2.md`)

1. ARCH §6.6 nennt die Demapper-Formeln in Gleitkomma; das Model legt Ganzzahlformeln fest (QPSK exakt gleich der
   Referenz; QAM: Schwellen s16.13, Stufenwerte s22.20, Abstände exakt, Skalierung `78 643 / 2^(12−bps)`).
   ARCH und PLAN sind nicht editiert; die Tabelle in ARCH §6.1 braucht keine Änderung (Zelle s16.13, Softbit u8).
2. Der Vergleich P3/P4 gegen die Basisvektoren maskiert die von der Referenz nicht geschriebenen Positionen (B1); der
   unmaskierte Vergleich läuft gegen `inj_*` (K4b).
3. Zusätzliche Dateien, die der PLAN nicht nennt: `tb/apm2/demap_ref.c`, `sweep_guard.py`, `result_md.py`,
   `tb/apm2/rom_request/`.
4. `viterbi.py` enthält neben der normativen skalaren Fassung eine numpy-Fassung (`decode_batch`); nur sie braucht numpy.
5. Über den PLAN hinaus geprüft: Steuerkanäle `Zellen → r3/b3`, CRC/Descrambler/DLCTRL (K6), Sätze mit Kanal (K10),
   Negativproben (N).

## OFFEN

1. **Basisvektoren / D09 §7.3 (B1):** Entweder D09 §7.3 korrigieren oder `ref/vectors` mit abgeschaltetem tcache neu
   erzeugen (ändert die 238 Summen; Sache von AP-H1/Projektleitung). AP-18 und AP-23 sollten bis dahin wie hier prüfen
   (Maske ab `W` gegen die Basis, unmaskiert gegen `inj_*`).
2. **RACH `Zellen → Softbits`** ohne Referenzvektor (B5); ein Dump von `rach_buffer` im Harness würde das schließen.
3. **Ohne Vergleichsmodus** gibt es für die Softbits ab `W` keinen Referenzwert (die Referenz berechnet sie nie). Geprüft
   ist: die übrigen Softbits ändern sich nicht, die dekodierten Bytes bleiben gleich (K5), und der Demapper selbst ist
   gegen die Bibliothek geprüft (K8). Ob der korrigierte Modus bei niedrigem SNR den Fehlerboden von MCS 5 beseitigt
   (ARCH §11 Nr. 9), ist nicht gemessen – das gehört zur PER-Messung von AP-M3/AP-27.
4. **Demapper-Konstanten als ROM:** `tb/apm2/rom_request/` ist ein Vorschlag; ob AP-18 die Schwellen/Stufenwerte als
   ROM-Datei (dann über AP-01 nach `rtl/rom/`) oder als Konstanten im Modul führt, ist dort zu entscheiden. Die Werte
   sind in jedem Fall die des Models.
5. **Hardware-Aufwand des QAM-Demappers** (≤ 24 Takte je Zelle, AP-18) ist nicht nachgewiesen. Das Model verlangt je
   Zelle 5 Abstände; mit `d = |r|² − 2·(I·C_I + Q·C_Q)·2^G + C_I² + C_Q²` sind das 12 Produkte 16 × 22 bit. Schutzbits
   G = 7 sind nicht zwingend: in der Messreihe (`docs/abweichungen/apm2.md` §2) hält jedes G ≥ 1 die Schranke |Δ| ≤ 1,
   G = 0 reißt sie bei 256-QAM für Zellen weit außerhalb der Konstellation (max |Δ| = 3). Eine Verkleinerung wäre eine
   Änderung des Models und müsste hier neu abgenommen werden.
6. **Nicht geprüft, weil nicht verlangt:** die UE-Empfangsstufen der `loop_*_ext`-Sätze (`a2…a4`); `vit_ref gen` gegen
   die Bibliothek (der Codierer darin ist nur gegen die zwei Testvektoren aus D04 §6.1/§6.2 geprüft, der Dekoder gegen
   alle Vektoren).
7. **`vecio.load_cfg` und `loop`-`cfg.txt`** (B6): Korrektur in AP-M1 offen.
8. NEON gegen SSE2 (ARCH §15 R9) bleibt nur am Quelltext begründet; alle Viterbi-Vektoren stammen vom x86-Host.

## Reproduktion

```
make -C tb/apm2 all          # Prüfsummen, C-Hilfsprogramme, alle Prüfpunkte, schreibt RESULT.md
make -C tb/apm2 quick        # Teilmenge, kein RESULT.md
python3 tb/apm2/sweep_guard.py                                  # Messreihe Schutzbits
python3 model/hnap_fxp/rx_backend.py ref/vectors/dl_mix /tmp/x  # Erwartungsdateien m1…m5
tb/apm2/build/vit_ref decode ref/vectors/dl_mix/r3_fecin_soft.txt /tmp/r4.txt
```
'''
