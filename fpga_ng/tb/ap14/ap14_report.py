#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap14_report.py - schreibt tb/ap14/RESULT.md aus den Messdateien eines Laufs von run_ap14.sh.

  ap14_report.py <build-verzeichnis> <RESULT.md>

Liest build/checks.txt, build/criteria.txt, build/meas_*.txt, build/vec/*.meta, build/sim/*.tb.rpt,
build/rom/*.txt und (falls vorhanden) synth_result.txt neben diesem Skript. Rechnet nichts nach und
bewertet nichts: erfuellt/nicht erfuellt stammt aus build/criteria.txt.
"""
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

KTEXT = [
    ('K0', 'Regel 7', 'Vektorbestand `ref/vectors` unverändert (238 Einträge)'),
    ('K1', 'PLAN', 'Ebene B exakt, `DW` 24 vorwärts (TWF 16), ≥ 10 000 Blöcke inkl. Vollausschlag'),
    ('K2', 'PLAN', 'Ebene B exakt, `DW` 25 invers (TWF 16), ≥ 10 000 Blöcke inkl. Vollausschlag'),
    ('K3', 'zusätzlich', 'Ebene B exakt, `DW` 27 invers, TWF 18 (Sendeformat `FMT_M1` aus AP-M1), ≥ 10 000 Blöcke'),
    ('K4', 'PLAN (Vektorquelle)', '`s6_ifft_in → s7` über das Model (`tx.py`), alle 10 Sätze, beide Sendeformate, exakt'),
    ('K5', 'PLAN', 'Ebene C: relativ ≤ 2^−14 gegen naive DFT (DUT-Ausgang, double)'),
    ('K6', 'PLAN', '≤ 700 Takte je Transformation'),
    ('K7', 'zusätzlich', 'Überlauf: Umlauf und Flag `ovf` bitgenau wie das Model'),
    ('K8', 'Regel 5', 'Raster: dicht / Zufallsraster mit Reset / Strobe 128 fest und 390/391 – identische Ausgaben'),
    ('K9', 'Regel 4', 'drei Werkzeugstufen (iverilog, Verilator, xvlog)'),
    ('K10', 'zusätzlich', 'Drehfaktor-ROM = Model = unabhängige Rechnung; jedes gekippte ROM-Bit wird erkannt'),
    ('K11', 'Regel 3', 'Negativproben liefern Exit-Code ≠ 0'),
]


def kvfile(fn):
    d = {}
    try:
        with open(fn) as f:
            for l in f:
                l = l.strip()
                if '=' in l and not l.startswith('['):
                    k, v = l.split('=', 1)
                    d[k] = v
    except OSError:
        pass
    return d


def rpt(fn):
    try:
        with open(fn) as f:
            return f.read().split()
    except OSError:
        return []


def g(d, k):
    return d.get(k, '?')


def gi(l, i):
    return l[i] if len(l) > i else '?'


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    B, out = argv[1], argv[2]
    crit = {}
    with open(os.path.join(B, 'criteria.txt')) as f:
        for l in f:
            t = l.split()
            crit[t[0]] = (t[1], t[2], t[3])
    checks = [l.rstrip('\n') for l in open(os.path.join(B, 'checks.txt'))]
    meta = lambda n: kvfile(os.path.join(B, 'vec', n + '.meta'))
    meas = lambda n: kvfile(os.path.join(B, 'meas_%s.txt' % n))
    sim = lambda n: rpt(os.path.join(B, 'sim', n + '.tb.rpt'))
    cmpr = lambda n: rpt(os.path.join(B, 'sim', n + '.cmp.rpt'))
    allok = all(v[0] == 'PASS' for v in crit.values()) and len(crit) == len(KTEXT)
    cfgs = [('fwd24', '24, vorwärts, 16', 'K1'), ('inv25', '25, invers, 16', 'K2'), ('inv27', '27, invers, 18', 'K3')]

    L = []
    A = L.append
    A('# AP-14 – `hnap_fft64` (64-Punkt-FFT/IFFT) – Protokoll')
    A('')
    A('Erzeugt von `tb/ap14/ap14_report.py` am %s aus dem Lauf `make -C tb/ap14 all`.'
      % datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
    A('Alle Zahlen sind gemessen (Dateien unter `tb/ap14/build/`); bewertet wird in `run_ap14.sh`.')
    A('')
    A('**Gesamtergebnis: %s**' % ('alle Kriterien erfüllt (Exit-Code 0)' if allok else 'NICHT alle Kriterien erfüllt (Exit-Code 1)'))
    A('')
    A('## 1. Lieferumfang')
    A('')
    A('| Datei | Inhalt |')
    A('|---|---|')
    A('| `rtl/hnap_fft64.v` | FFT/IFFT, Parameter `DW`, `INVERSE`, `TWF`, `TW_FILE` |')
    A('| `tb/ap14/tb_ap14.v` | Testbench (ein Quelltext für alle Konfigurationen und Raster) |')
    A('| `tb/ap14/run_ap14.sh`, `Makefile` | Ablauf, Bewertung; `make all`, `make synth`, `make clean` |')
    A('| `tb/ap14/ap14_prep.py` | Model-Dateien → Stimulus/Sollwerte (`$readmemh`) |')
    A('| `tb/ap14/ap14_levelc.py` | Ebene C: DUT-Ausgang gegen naive DFT in double |')
    A('| `tb/ap14/ap14_tw.py` | Drehfaktor-ROM: Erzeugung (TWF 18), Prüfung, Mutationstest |')
    A('| `tb/ap14/ap14_neg.py` | verfälschte Dateien für die Negativproben |')
    A('| `tb/ap14/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese |')
    A('| `docs/abweichungen/ap14.md` | Präzisierungen/Abweichungen gegenüber ARCH/PLAN |')
    A('')
    A('## 2. Kriterien')
    A('')
    A('| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen |')
    A('|---|---|---|---|---|')
    for k, src, txt in KTEXT:
        c = crit.get(k, ('FEHLT', '?', '?'))
        A('| %s | %s | %s | **%s** | %s, %s |' % (k, src, txt, 'erfüllt' if c[0] == 'PASS' else 'NICHT erfüllt', c[1], c[2]))
    A('')
    A('## 3. Messwerte')
    A('')
    A('### 3.1 Ebene B (bitgenau gegen `model/hnap_fxp/fft64.py`)')
    A('')
    A('| Konfiguration (DW, Richtung, TWF) | Blöcke | davon nur ±Vollausschlag | Nullblöcke | Eingang max | Ausgang max | verglichene Worte | Abweichungen | Kriterium |')
    A('|---|---:|---:|---:|---:|---:|---:|---:|---|')
    for n, txt, k in cfgs:
        m = meta(n); c = cmpr(n + '_hs0')
        A('| %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (txt, g(m, 'NBLK'), g(m, 'N_FULLSCALE'), g(m, 'N_ZERO'),
                                                           g(m, 'IN_MAXABS'), g(m, 'OUT_MAXABS'), gi(c, 2), gi(c, 3), k))
    A('')
    A('Stimulus: `fft64.py gen … --n 10000 --seed 1` (Null, DC ±Vollausschlag, alternierend, 7 Einzelträger als')
    A('Rechteck mit Vollausschlag, 3 Impulse, 64 Blöcke nur aus Extremwerten, Rest gleichverteilt im Eingangsformat')
    A('s16 / s18 / s20). „nur ±Vollausschlag“ zählt Blöcke, in denen jeder der 128 Werte auf einem Formatende liegt.')
    A('')
    A('### 3.2 `s6_ifft_in → s7` über das Model der Sendekette (`tx.py`)')
    A('')
    A('| Sendeformat | DW / TWF | Sätze | Symbole in s6 | davon mit IFFT (Blöcke) | größter Zellbetrag | verglichene Worte | Abweichungen |')
    A('|---|---|---:|---:|---:|---:|---:|---:|')
    for f, txt, dw in (('arch', '`FMT_ARCH` (s18.6)', '25 / 16'), ('m1', '`FMT_M1` (s20.8)', '27 / 18')):
        m = meta('tx_' + f); c = cmpr('tx_%s_hs0' % f)
        A('| %s | %s | %s | %s | %s | %s | %s | %s |' % (txt, dw, g(m, 'N_SETS'), g(m, 'N_SYM_S6'), g(m, 'NBLK'),
                                                      g(m, 'IN_MAXABS'), gi(c, 2), gi(c, 3)))
    A('')
    A('Die Blockzahl ist die Zahl aller s7-Datensätze der 10 Sätze (`ap14_prep.py` bricht ab, wenn einer nicht zugeordnet')
    A('werden kann); die Mindestzahl 2000 in `run_ap14.sh` ist eine eigene Plausibilitätsschranke, kein PLAN-Wert.')
    A('Eingang ist `m_s6_ifft_in.txt` (64 Zellen je Symbol), Sollwert die Werte 4…67 von `m_s7_ifft_raw.txt`')
    A('(68 Werte = 4 CP + 64, vor Abschneiden und Sättigung). Symbole ohne IFFT (S0a/S0b/S1 aus dem Präambel-ROM,')
    A('nicht gesendete Symbole) haben keinen s7-Datensatz und entfallen. Die Stufe „Abschneiden zur Null/Sättigen“')
    A('(`m_s7_time_i16.txt`) gehört zu `hnap_ofdm_tx` (AP-21) und wird hier nicht geprüft.')
    A('')
    A('### 3.3 Ebene C (DUT-Ausgang gegen naive DFT in double)')
    A('')
    A('Maß: je Block `max_k |X_dut − X_dft| / max_k |X_dft|`; Grenze 2^−14 = 6,1035e-05. Nullblöcke müssen exakt 0 liefern.')
    A('')
    A('| Satz | Blöcke | größter Wert (Kriterium) | Block | Nullblöcke / falsch | größter Fehler absolut (LSB) | relativ zum Vollausschlag 2^(DW−1) | RMS-Verhältnis max |')
    A('|---|---:|---:|---:|---:|---:|---:|---:|')
    for n, txt in (('fwd24', 'Zufall, 24 vorwärts'), ('inv25', 'Zufall, 25 invers'), ('inv27', 'Zufall, 27 invers TWF 18'),
                   ('tx_arch', 's6 `FMT_ARCH`, 25 invers'), ('tx_m1', 's6 `FMT_M1`, 27 invers TWF 18')):
        m = meas(n)
        A('| %s | %s | %s | %s | %s / %s | %s | %s | %s |' % (txt, g(m, 'N_BLK'), g(m, 'REL_BLKMAX_MAX'), g(m, 'REL_BLKMAX_WORST_BLK'),
                                                            g(m, 'N_ZERO_BLK'), g(m, 'ZERO_BAD'), g(m, 'ABS_MAX_LSB'),
                                                            g(m, 'REL_FULLSCALE_MAX'), g(m, 'REL_RMS_MAX')))
    A('')
    A('### 3.4 Taktzahlen')
    A('')
    A('| Lauf | start → done (min / max) | erstes `in_valid` → done (min / max) | Blöcke | Takte gesamt |')
    A('|---|---:|---:|---:|---:|')
    for n, txt, _ in cfgs:
        for s, st in (('_hs0', 'dicht'), ('_hs1', 'Zufallsraster'), ('_stb_128', 'Strobe 128'), ('_stb_390', 'Strobe 390/391')):
            r = sim(n + s)
            A('| %s, %s | %s / %s | %s / %s | %s | %s |' % (txt, st, gi(r, 0), gi(r, 1), gi(r, 2), gi(r, 3), gi(r, 4), gi(r, 5)))
    A('')
    A('Zusammensetzung: 1 Übernahmetakt + 420 Rechentakte (6 Stufen × (32 Butterflies + 3 Leerplätze) × 2 Takte) + 64')
    A('Ausgabetakte = 485; mit 64 Ladetakten bei dichtester Eingabe (start mit dem letzten Wert) 549. „erstes `in_valid` →')
    A('done“ zählt beide Randtakte mit; in den Zufalls- und Strobe-Läufen enthält der Wert die Eingabepausen der Testbench')
    A('und ist dort kein Kriterium. Die Rechenzeit hängt nicht von den Daten ab (min = max in jedem Lauf).')
    A('')
    A('### 3.5 Überlauf, Raster, Reset')
    A('')
    A('| Konfiguration | Blöcke Überlaufsatz | davon mit `ovf` | Abweichungen Daten / Flag (dicht) | Resets mitten im Block | Störpulse bei busy | Ausgabe dicht = Zufallsraster+Reset |')
    A('|---|---:|---:|---:|---:|---:|---|')
    chk = {}
    for l in checks:
        t = l.split()
        if len(t) >= 3:
            chk[t[2]] = t[1]
    for n, txt, _ in cfgs:
        m = meta(n + '_ovf'); c = cmpr(n + '_ovf_hs0'); o = rpt(os.path.join(B, 'sim', n + '_ovf_hs0.ovf.rpt'))
        r = sim(n + '_ovf_hs1_rst')
        A('| %s | %s | %s | %s / %s | %s | %s | %s |' % (txt, g(m, 'NBLK'), g(m, 'N_OVF'), gi(c, 3), gi(o, 3), gi(r, 6), gi(r, 7),
                                                      'identisch' if chk.get(n + '_ovf_raster_reset_identisch') == 'PASS' else 'VERSCHIEDEN'))
    A('')
    A('Der Überlaufsatz verschränkt Blöcke mit Eingängen über den ganzen `DW`-Bereich (`fft64.py gen --iw DW --seed 2`)')
    A('mit Blöcken ohne Überlauf; damit ist auch das Löschen des Flags beim nächsten `start` geprüft.')
    A('Zufallsraster: Eingabefolge je Block permutiert (`in_idx = (i·a + b) mod 64`, a ungerade), Pausen von 0…7 Takten,')
    A('`start` 0…7 Takte verzögert, während `busy` eingestreute `in_valid`/`start`-Pulse mit Zufallsdaten; bei jedem')
    A('5. Block des Überlaufsatzes ein Reset während Laden oder Rechnung, danach wird der Block neu geladen.')
    A('Strobe-Läufe (`hnap_tb_strobe`, ein Eingabewert je `smp_stb`, je %s Blöcke): Ausgabe bei 128 Takten fest und bei'
      % g(meta('fwd24_stb'), 'NBLK'))
    A('390/391 im Wechsel identisch und gleich dem dichten Lauf: %s.'
      % ', '.join('%s %s' % (n, 'ja' if chk.get(n + '_strobe_128_gleich_390') == 'PASS' and chk.get(n + '_strobe_gleich_dicht') == 'PASS' else 'NEIN')
                  for n, _, _ in cfgs))
    A('')
    A('### 3.6 Drehfaktor-ROM')
    A('')
    A('| ROM | Worte | Abweichungen zum Model | zur unabhängigen Rechnung | Mutationen (jedes Bit einzeln gekippt) | unerkannt |')
    A('|---|---:|---:|---:|---:|---:|')
    c16 = kvfile(os.path.join(B, 'rom', 'check16.txt')); c18 = kvfile(os.path.join(B, 'rom', 'check18.txt'))
    for nm, c, mf in (('`rtl/rom/twiddle64.hex` (s18.16), DUT 24 vorwärts', c16, 'mut16_fwd24'),
                      ('`rtl/rom/twiddle64.hex` (s18.16), DUT 25 invers', c16, 'mut16_inv25'),
                      ('`twiddle64_tx_s20p18.hex` (s20.18), DUT 27 invers', c18, 'mut18_inv27')):
        mm = kvfile(os.path.join(B, 'rom', mf + '.txt'))
        A('| %s | %s | %s | %s | %s | %s |' % (nm, g(c, 'N_WORDS'), g(c, 'DIFF_MODEL'), g(c, 'DIFF_INDEP'), g(mm, 'N_MUT'), g(mm, 'N_UNDETECTED')))
    A('')
    A('Unabhängige Rechnung: `round(cos/sin(2πt/64)·2^TWF)` in 60-stelliger Dezimalarithmetik (Taylorreihe). Der')
    A('Mutationstest lädt das veränderte ROM über `+tw_override=` in das DUT und verlangt einen fehlgeschlagenen')
    A('Ebene-B-Vergleich (%s Zufallsblöcke je Lauf).' % g(meta('fwd24_neg'), 'NBLK'))
    A('')
    sr = os.path.join(HERE, 'synth_result.txt')
    A('### 3.7 Synthese (informativ, kein Kriterium)')
    A('')
    if os.path.exists(sr):
        A('`make synth` (Vivado 2022.2, out-of-context, xc7z020clg400-1, 10 ns; nur Synthese, keine Platzierung):')
        A('')
        A('| Konfiguration | LUT | davon LUT-RAM | FF | DSP48E1 | RAMB36 | RAMB18 | WNS (Schätzung nach Synthese) |')
        A('|---|---:|---:|---:|---:|---:|---:|---:|')
        cur = None; d = {}
        blocks = []
        for l in open(sr):
            l = l.strip()
            if l.startswith('['):
                cur = l.strip('[]'); d = {}; blocks.append((cur, d))
            elif '=' in l and cur:
                k, v = l.split('=', 1); d[k] = v
        for nm, d in blocks:
            A('| %s | %s | %s | %s | %s | %s | %s | %s ns |' % (nm, g(d, 'LUT'), g(d, 'LUTRAM'), g(d, 'FF'), g(d, 'DSP'), g(d, 'RAMB36'), g(d, 'RAMB18'), g(d, 'WNS_NS')))
        A('')
        A('Stand der Datei `synth_result.txt`; sie wird von `make all` nicht neu erzeugt. ARCH §7 schätzt für beide')
        A('Instanzen zusammen 900 LUT, 1200 FF, 6 DSP, 1 RAMB36. Vivado legt den Arbeitsspeicher (64 × 2·DW bit) in Block-RAM;')
        A('das Drehfaktor-ROM ist per Attribut LUT-ROM. `DW` 27 mit TWF 18 braucht mehr DSP, weil 27 × 20 bit nicht in ein')
        A('DSP48E1 (25 × 18) passt.')
    else:
        A('`synth_result.txt` fehlt (`make synth` nicht gelaufen).')
    A('')
    A('## 4. Schnittstelle und Festlegungen für Nachfolgepakete')
    A('')
    A('- Ports wie ARCH §6.3, ergänzt um `busy` und `ovf`; Parameter ergänzt um `TWF` und `TW_FILE`')
    A('  (Einzelheiten und Begründung: `docs/abweichungen/ap14.md`).')
    A('- Laden nur bei `busy = 0`, alle 64 Plätze, Reihenfolge und Pausen beliebig; `start` darf mit dem letzten')
    A('  `in_valid` zusammenfallen. Ausgabe: 64 Takte in Folge ohne Gegendruck, `done` im Takt von `out_idx = 63`.')
    A('- Empfang: `DW = 24, INVERSE = 0, TWF = 16`, ROM `rtl/rom/twiddle64.hex`.')
    A('- Sendekette: `DW = 25, INVERSE = 1, TWF = 16` (ARCH-Format) oder `DW = 27, INVERSE = 1, TWF = 18`')
    A('  (`FMT_M1`); beide sind bitgenau gegen das Model geprüft. Das TWF-18-ROM liegt seit Stufe 4 in `rtl/rom/`')
    A('  (`twiddle64_tx_s20p18.hex`, `tools/gen_roms.py`, ARCH §17 W1 erledigt).')
    A('- In einem Simulator muss `TW_FILE` auf einen vom Arbeitsverzeichnis aus gültigen Pfad zeigen.')
    A('')
    A('## 5. OFFEN')
    A('')
    A('1. **Sendeformat** (aus AP-M1 übernommen, nicht von AP-14 zu entscheiden): das PLAN-Kriterium nennt `DW` 25')
    A('   invers; normativ im Model ist `FMT_M1` (`DW` 27, TWF 18). `hnap_fft64` erfüllt beide. Fällt die Wahl auf')
    A('   `FMT_M1`, muss AP-01 `twiddle64_tx_s20p18.hex` nach `rtl/rom/` aufnehmen (Inhalt: `ap14_tw.py gen`, identisch')
    A('   zum Vorschlag `tb/apm1/rom_request/`). **[Stufe 4] erledigt:** `FMT_M1` ist normativ, das ROM liegt in')
    A('   `rtl/rom/` und wird hier direkt benutzt (K10 `rom18_rtlrom_gleich_model`).')
    A('2. **Pfad der ROM-Datei in der Synthese:** `$readmemh(TW_FILE)` mit relativem Namen hängt vom Arbeitsverzeichnis')
    A('   des Werkzeugs ab. Geprüft ist nur der absolute Pfad (`make synth`). Die Regelung für alle ROM-Module')
    A('   gehört in das Build-Skript (AP-31/Board).')
    A('3. **Ressourcen:** nur Synthese-Schätzung, keine Implementierung; die Speicherart (Block-RAM statt')
    A('   LUT-RAM) ist Vivado überlassen und nicht festgelegt.')
    A('4. **Kein Löschen des Arbeitsspeichers:** ein Auftraggeber, der nicht alle 64 Plätze schreibt (z. B. nur')
    A('   belegte Träger), bekommt Reste der vorigen Transformation. ARCH §6.3 sieht keinen Löscheingang vor;')
    A('   `hnap_ofdm_tx` (AP-21) muss Nullträger ausdrücklich schreiben.')
    A('5. **Ebene-C-Maß:** PLAN nennt „relativ ≤ 2^−14“ ohne Bezugsgröße. Gemessen ist relativ zum Blockmaximum')
    A('   (wie AP-M1 A2). Je Bin relativ ist das Kriterium bei Bins nahe 0 grundsätzlich nicht erfüllbar')
    A('   (Rundungsfehler bis einige LSB, Tabelle 3.3).')
    A('')
    A('## 6. Einzelprüfungen des Laufs')
    A('')
    A('```')
    L.extend(checks)
    A('```')
    with open(out, 'w') as f:
        f.write('\n'.join(L) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
