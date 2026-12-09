#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap19_report.py - schreibt tb/ap19/RESULT.md aus den Messdateien eines Laufs von run_ap19.sh.

  ap19_report.py <build-verzeichnis> <RESULT.md>

Liest build/checks.txt, build/criteria.txt, build/meas_*.txt, build/vec/*.meta, build/sim/*.tb.rpt,
build/model_sha256.txt und (falls vorhanden) synth_result.txt neben diesem Skript. Rechnet nichts nach
und bewertet nichts: erfuellt/nicht erfuellt stammt aus build/criteria.txt.
"""
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

KTEXT = {
    'K0': 'Vektorbestand `ref/vectors` unverändert (238 Einträge, PLAN §1 Regel 7)',
    'K1': '`hnap_nco` Ebene B exakt gegen `nco.py` (sin/cos, `mix_down`, `mix_up`, Akkumulator)',
    'K2': 'NCO-Index bitgenau zur Formel `((θ + 2^21) >> 22) & 0x3ff`, voller Umlauf, negative Frequenzworte',
    'K3': '`hnap_rx_ringbuf` + `hnap_rx_load` Ebene B exakt gegen `ringbuf.py`/`nco.py`/`fft64.py`',
    'K4': 'Fenster mit beliebigem Endindex inkl. Ringüberlauf (Abdeckung gezählt)',
    'K5': 'Energie `E` exakt (inkl. 0 und Vollausschlag 2^37, unabhängig nachgerechnet)',
    'K6': 'drei Werkzeugstufen je RTL-Datei (iverilog, verilator, xvlog), Testbenches mit `--tb`',
    'K7': 'Strobe-Vertrag: 128 fest und 390/391 identisch; NCO dicht/Zufallspausen; Reset mitten im Auftrag',
    'K8': 'Taktzahlen und Budget (PLAN §1 Regel 6)',
    'K9': 'Negativproben (verfälschter Sollwert/Stimulus → Exit-Code ≠ 0)',
    'K10': 'Mutationstest des RTL (jede Mutation erkannt)',
    'K11': 'Ergänzungen des Laders (Blockexponent, `mix_from`) exakt gegen `rx_frontend.load_window` (AP-M3)',
}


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


def words(fn):
    try:
        with open(fn) as f:
            return f.read().split()
    except OSError:
        return []


def g(d, k):
    return d.get(k, '?')


def main(argv):
    if len(argv) != 3:
        sys.stderr.write(__doc__)
        return 2
    B, out = argv[1], argv[2]
    crit = {}
    with open(os.path.join(B, 'criteria.txt')) as f:
        for l in f:
            t = l.split()
            crit[t[0]] = (t[1], t[2].split('=')[1], t[3].split('=')[1])
    checks = [l.rstrip('\n') for l in open(os.path.join(B, 'checks.txt'))]
    V = lambda n: kvfile(os.path.join(B, 'vec', n + '.meta'))
    S = lambda n: kvfile(os.path.join(B, 'sim', n + '.tb.rpt'))
    cmpr = lambda n, st: words(os.path.join(B, 'sim', '%s.%s.rpt' % (n, st)))
    nm = V('nco')
    mi = kvfile(os.path.join(B, 'meas_nco_idx.txt'))
    mm = kvfile(os.path.join(B, 'meas_mut.txt'))
    allok = all(v[0] == 'PASS' for v in crit.values())
    ef = lambda ok: 'erfüllt' if ok else '**nicht erfüllt**'
    kok = lambda *ks: all(crit.get(k, ('FAIL',))[0] == 'PASS' for k in ks)
    L = []
    A = L.append
    A('# RESULT – AP-19 `hnap_nco`, `hnap_rx_ringbuf`, `hnap_rx_load`')
    A('')
    A('Erzeugt von `tb/ap19/ap19_report.py` aus dem Lauf `make -C tb/ap19 all` vom %s. Alle Zahlen sind gemessen '
      '(Dateien unter `tb/ap19/build/`); erfüllt/nicht erfüllt stammt aus den Exit-Codes und Vergleichsberichten des '
      'Laufs, nicht aus diesem Skript.' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
    A('')
    A('**Gesamtergebnis: %s** (Exit-Code von `make all`: %d).' % ('alle Kriterien erfüllt' if allok else 'NICHT alle Kriterien erfüllt', 0 if allok else 1))
    A('')
    A('## 1. Abnahmekriterien des Plans (PLAN §3, Zeile AP-19)')
    A('')
    A('| Plan-Kriterium | Ergebnis | Messwert |')
    A('|---|---|---|')
    c = cmpr('nco_hs0', 'cmp')
    w0 = [cmpr('win_m0', s) for s in ('ld', 'fo', 'rs')]
    b0 = [cmpr('basic_m0', s) for s in ('ld', 'fo', 'rs')]
    r0 = [cmpr('rt_m0', s) for s in ('ld', 'fo', 'rs')]
    def nn(r):
        return '%s/%s Worte, %s Abweichungen' % (r[2] if len(r) > 2 else '?', r[1] if len(r) > 1 else '?', r[3] if len(r) > 3 else '?')
    A('| Ebene B exakt (gegen `nco.py`, `ringbuf.py`) | %s | NCO: %s. Lader, amtlicher Satz (`ringbuf.py gen`, Rohdaten `dl_mcs0/r0_rxin_i12.txt`, %s Fenster): '
      'Laderausgabe %s; FFT-Ausgang %s; Ergebnisworte (Energie, valid, θ_next) %s. Satz „basic“ (%s Fenster): %s / %s / %s. Echtzeit-Satz „rt“ (%s Fenster): %s / %s / %s |'
      % (ef(kok('K1', 'K3')), nn(c), g(V('win'), 'N_JOB'), nn(w0[0]), nn(w0[1]), nn(w0[2]),
         g(V('basic'), 'N_JOB'), nn(b0[0]), nn(b0[1]), nn(b0[2]), g(V('rt'), 'N_JOB'), nn(r0[0]), nn(r0[1]), nn(r0[2])))
    A('| NCO-Index bitgenau zur Formel `((θ + 2^21) >> 22) & 0x3ff` über einen vollen Umlauf und negative Frequenzworte | %s | '
      '%s Phasenwerte aus `nco.py gen`: Formel gegen Model-Spalte %s Abweichungen; DUT-Ausgang `out_idx` unabhängig vom Model nachgerechnet: '
      '%s Werte, %s Abweichungen (sin gegen ROM: %s, cos gegen ROM: %s), %s verschiedene Indexwerte. Datensätze mit vollem Umlauf aller 1024 Indizes: '
      '%s mit positivem, %s mit negativem Frequenzwort (von je %s/%s); Phasenüberläufe über 2^32: %s aufwärts, %s abwärts; %s Umschaltpunkte (θ = i·2^22 + 2^21 − 1, +0, +1) |'
      % (ef(kok('K2')), g(nm, 'N_IDX'), g(nm, 'N_IDX_FORMULA_BAD'), g(mi, 'N'), g(mi, 'BAD_IDX'), g(mi, 'BAD_SIN'), g(mi, 'BAD_COS'),
         g(mi, 'IDX_DISTINCT'), g(nm, 'N_REC_POS_FULL'), g(nm, 'N_REC_NEG_FULL'), g(nm, 'N_REC_POS'), g(nm, 'N_REC_NEG'),
         g(nm, 'N_WRAP_UP'), g(nm, 'N_WRAP_DOWN'), g(nm, 'N_EDGE')))
    vw, vb = V('win'), V('basic')
    A('| Fenster mit beliebigem Endindex inkl. Ringüberlauf | %s | amtlicher Satz: %s Fenster, davon %s mit Überlauf der 8-bit-Adresse, %s über den Umlauf des 32-bit-Index, '
      '%s am ältesten zulässigen Rand (Ende = t_wr − 193), %s am jüngsten (Ende = t_wr − 1). Satz „basic“: %s Fenster, %s / %s / %s / %s, '
      'dazu %s ungültige Fenster (überschrieben bzw. noch nicht geschrieben; `res_ok` = Model-`valid`), %s ohne Mischen, %s Rohausgaben ohne FFT, %s Fenster zum selben Abtastwert |'
      % (ef(kok('K3', 'K4')), g(vw, 'N_JOB'), g(vw, 'N_ADDR_WRAP'), g(vw, 'N_T32_WRAP'), g(vw, 'N_EDGE_OLD'), g(vw, 'N_EDGE_NEW'),
         g(vb, 'N_JOB'), g(vb, 'N_ADDR_WRAP'), g(vb, 'N_T32_WRAP'), g(vb, 'N_EDGE_OLD'), g(vb, 'N_EDGE_NEW'),
         g(vb, 'N_INVALID'), g(vb, 'N_NOMIX'), g(vb, 'N_RAW'), g(vb, 'N_SAME_JW')))
    me = {s: kvfile(os.path.join(B, 'meas_energy_%s.txt' % s)) for s in ('win', 'basic', 'ext')}
    A('| Energie `E` exakt | %s | Vergleich gegen `RingBuf.energy` in den Ergebnisworten (oben). Unabhängige Nachrechnung Σ i² + q² aus den Stimulusdateien: '
      'amtlich %s Fenster / %s Abweichungen, basic %s / %s, ext %s / %s. Darunter E = 0: %s Fenster, E = 2^37 (Vollausschlag, 64 × (−32768, −32768)): %s Fenster; '
      'größter Wert %s |'
      % (ef(kok('K5')), g(me['win'], 'N'), g(me['win'], 'BAD_E'), g(me['basic'], 'N'), g(me['basic'], 'BAD_E'),
         g(me['ext'], 'N'), g(me['ext'], 'BAD_E'), g(me['basic'], 'N_E_ZERO'), g(me['basic'], 'N_E_FULL'), g(me['basic'], 'E_MAX')))
    A('')
    A('## 2. Alle Kriterien des Laufs')
    A('')
    A('| Nr. | Kriterium | Ergebnis | Prüfungen | fehlgeschlagen |')
    A('|---|---|---|---|---|')
    for k in sorted(crit, key=lambda x: int(x[1:])):
        A('| %s | %s | %s | %s | %s |' % (k, KTEXT.get(k, ''), ef(crit[k][0] == 'PASS'), crit[k][1], crit[k][2]))
    A('')
    A('K0–K5 und K6–K8 gehen auf den Plan zurück (§3 Zeile AP-19, §1 Regeln 3–7). K9–K11 sind Zusätze dieses Pakets; '
      'sie gehen ebenfalls hart in den Exit-Code ein. K11 hängt an `model/hnap_fxp/rx_frontend.py` (AP-M3, zum Zeitpunkt '
      'des Laufs noch nicht abgenommen) – siehe OFFEN Nr. 1.')
    A('')
    A('## 3. Testsätze')
    A('')
    A('Sollwerte kommen ausschließlich aus dem Golden-Model (`ap19_prep.py` ruft es auf und packt die Worte). '
      'Benutzter Model-Stand (SHA-256):')
    A('')
    A('```')
    try:
        A(open(os.path.join(B, 'model_sha256.txt')).read().rstrip())
    except OSError:
        A('?')
    A('```')
    A('')
    A('NCO-Satz (`nco.py gen --n 20000 --seed 1` + `nco.mix_up`): %s Fälle = %s Index-/Akkumulatorfälle (10 Frequenzworte, '
      'davon 5 negativ, inkl. ±2^22, 0x7fffffff, −2^31; nur der erste Wert je Datensatz setzt die Phase, danach läuft der '
      'Akkumulator des DUT) + %s `mix_down` + %s `mix_up` + 2000 Bypass-/Mischfälle im Wechsel (%s Bypass); %s Fälle mit Sättigung am Ausgang; '
      'in %s Fällen wird die Phase einen Takt vorher über `in_set` ohne `in_valid` geladen.'
      % (g(nm, 'N'), g(nm, 'N_IDX'), g(nm, 'N_MIX'), g(nm, 'N_UP'), g(nm, 'N_BYP'), g(nm, 'N_SAT'), g(nm, 'N_PRE')))
    A('')
    A('| Satz | Quelle | Betrieb | Abtastwerte | Fenster | mit FFT | roh | gemischt | ungültig | Adr.-Überlauf | 2^32-Umlauf | E = 0 | E = 2^37 | Exponent |')
    A('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
    for name, src, mode in (('win', '`ringbuf.py gen --n 500 --seed 1 --raw dl_mcs0/r0_rxin_i12.txt` (unverändert)', 'angehalten'),
                            ('basic', '`ap19_prep.py gen basic`, Rohdaten `dl_mix`', 'angehalten'),
                            ('rt', '`ap19_prep.py gen rt`, Rohdaten `dl_mcs6`', 'Echtzeit'),
                            ('ext', '`ap19_prep.py gen ext`, Rohdaten `dl_mcs3`', 'angehalten')):
        m = V(name)
        A('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s…%s |'
          % (name, src, mode, g(m, 'NSMP'), g(m, 'N_JOB'), g(m, 'N_FFT'), g(m, 'N_RAW'), g(m, 'N_MIX'), g(m, 'N_INVALID'),
             g(m, 'N_ADDR_WRAP'), g(m, 'N_T32_WRAP'), g(m, 'N_E_ZERO'), g(m, 'N_E_MAX'), g(m, 'EXP_MIN'), g(m, 'EXP_MAX')))
    A('')
    A('- **angehalten** (`+gate=1`): der Abtasttakt ruht, solange ein fälliger Auftrag wartet oder läuft. Das ist die '
      'Lesevorschrift des Models (`ringbuf.py`: „Die Fenster werden nach dem Schreiben von t_wr − 1 gelesen“) und nach dem '
      'Kern-Vertrag zulässig (nur ein Mindestabstand der Strobes ist garantiert). Nur so sind Fenster am Rand der '
      'Gültigkeit (Ende = t_wr − 193) und ungültige Fenster eindeutig prüfbar: der amtliche Satz enthält Fenster auf '
      'aufeinanderfolgenden Abtastwerten, und Lader + FFT brauchen 937 Takte, also gut 7 Abtastwerte bei 128 Takten.')
    A('- **Echtzeit** (`+gate=0`): der Abtasttakt läuft frei, fällige Aufträge warten in einer Schlange, bis der Lader frei '
      'ist (retrospektive Verarbeitung, ARCH §5.4); Fensterende höchstens 64 Abtastwerte zurück, %s Aufträge auf '
      'unmittelbar aufeinanderfolgenden Abtastwerten.' % g(V('rt'), 'N_CONSEC'))
    A('- Alle Sätze: Abtastindex startet kurz vor 2^32 und läuft über. Abschnitte der eigenen Sätze: Rohdaten (I12 << 4), '
      'Zufall über den ganzen Bereich, Vollausschlag-Ecken, Stille, Dauer-Vollausschlag (−32768, −32768), leise Pegel, '
      'größter Betrag genau −2^k. `n_ref` bis ±2^31 vom Fenster entfernt, Δθ über den ganzen s32-Bereich inkl. 0, '
      '0x7fffffff, −2^31.')
    A('- Im Satz „ext“ sind X, e und E die Rückgabewerte von `rx_frontend.load_window`. Die Sollwerte der Laderausgabe '
      '(FFT-Eingang) gibt das Model dort nicht heraus; `ap19_prep.py` setzt sie aus `nco.mix_down`/`nco.phase_at` nach der '
      'Definition im Kopf von `rx_frontend.py` zusammen und bricht ab, wenn `fft64.py` daraus nicht exakt das X des Models macht.')
    A('')
    A('## 4. Strobe-Vertrag, Reset (K7)')
    A('')
    A('| Lauf | Strobe | Betrieb | Aufträge | Takte gesamt | Resets mitten im Auftrag | Ausgaben identisch zu |')
    A('|---|---|---|---|---|---|---|')
    for n, ref_ in (('win_m0', '–'), ('win_m1', 'win_m0'), ('basic_m0', '–'), ('basic_m1', 'basic_m0'), ('basic_m0_rst', 'basic_m0'),
                    ('rt_m0', '–'), ('rt_m1', 'rt_m0'), ('ext_m0', '–'), ('ext_m1', 'ext_m0'), ('ext_m1_rst', 'ext_m0')):
        r = S(n)
        A('| %s | %s | %s | %s | %s | %s | %s |' % (n, '128 fest' if g(r, 'STROBE_MODE') == '0' else '390/391',
          'angehalten' if g(r, 'GATE') == '1' else 'Echtzeit', g(r, 'N_JOB'), g(r, 'CYCLES'), g(r, 'N_RESET'), ref_))
    A('')
    A('„Identisch“ = `cmp` der drei Ausgabedateien (Laderausgabe, FFT-Ausgang, Ergebnisworte) ohne Unterschied. '
      'Im Echtzeitlauf mit 128 Takten fielen %s Strobes in die Kopierphase eines Auftrags (gleichzeitiges Schreiben und Lesen '
      'des Rings). Reset-Läufe: abwechselnd 30 Takte (Kopierphase) und 200 Takte (Ausgabephase) nach der Annahme; der '
      'Auftrag wird neu gestellt, Ringpuffer und FFT bleiben unberührt.' % g(S('rt_m0'), 'N_STB_IN_COPY'))
    for n in ('nco_hs0', 'nco_hs1', 'nco_hs1_rst'):
        r = words(os.path.join(B, 'sim', n + '.tb.rpt'))
        if len(r) >= 6:
            A('')
            A('`%s`: %s Fälle, Latenz %s…%s Takte, kleinster Abstand zweier Übernahmen %s Takte, %s Resets mitten in der Rechnung, %s Takte gesamt.'
              % (n, r[2], r[0], r[1], r[5], r[4], r[3]))
    A('')
    A('## 5. Taktzahlen und Budget (K8)')
    A('')
    A('| Größe | Messwert | Bezug |')
    A('|---|---|---|')
    r = words(os.path.join(B, 'sim', 'nco_hs0.tb.rpt'))
    A('| `hnap_nco`: Übernahmetakt → Takt mit `out_valid` | %s…%s Takte, datenunabhängig | – |' % (r[0] if r else '?', r[1] if len(r) > 1 else '?'))
    A('| `hnap_nco`: Takte je Abtastwert bei dichtester Folge | %s | ARCH §6.3 schätzt 4 (Abweichung C1) |' % (r[5] if len(r) > 5 else '?'))
    js = [S(n) for n in ('win_m0', 'win_m1', 'basic_m0', 'basic_m1', 'rt_m0', 'rt_m1', 'ext_m0', 'ext_m1')]
    A('| `hnap_rx_load`: Annahmetakt → Takt mit `done` (ohne Warten auf die FFT) | %s…%s Takte in allen 8 Läufen | 65 Kopieren + 1 + 64 × 6 + 4 |'
      % (min(g(x, 'JOB_CLK_MIN') for x in js), max(g(x, 'JOB_CLK_MAX') for x in js)))
    A('| Lader + `hnap_fft64`: Annahme → FFT-`done` (ohne Wartezeit) | höchstens %s Takte | ein Symbol = 68 Abtastwerte × 128 = 8 704 Takte |'
      % max(int(g(x, 'TOT_CLK_MAX')) if g(x, 'TOT_CLK_MAX') != '?' else -1 for x in js))
    A('| Echtzeit, 128 Takte: größter Rückstau zwischen Fälligkeit und Annahme | %s Abtastwerte | Ring hält 192 Abtastwerte Reserve für ein 64er-Fenster |' % g(S('rt_m0'), 'QWAIT_MAX_SMP'))
    A('| Echtzeit, 390/391 Takte: größter Rückstau | %s Abtastwerte | – |' % g(S('rt_m1'), 'QWAIT_MAX_SMP'))
    A('| Echtzeit: längstes Warten des Laders auf die FFT | %s / %s Takte (128 / 390) | FFT 485 Takte |' % (g(S('rt_m0'), 'FFT_WAIT_MAX'), g(S('rt_m1'), 'FFT_WAIT_MAX')))
    A('| Echtzeit: Fenster mit `res_ok` = 0 | 0 von %s (Teil des Vergleichs) | Budget-Assertion: kein Fenster überschrieben |' % g(V('rt'), 'N_JOB'))
    A('| FFT-Überlauf (`ovf`) | 0 in allen Läufen (sonst `$fatal`) | Eingang s16, Ausgang ≤ 64 · 2 · 2^15 = 2^22 < 2^23 |')
    A('')
    A('## 6. Negativproben (K9) und Mutationstest (K10)')
    A('')
    A('Negativproben: je eine Datei mit genau einem gekippten Bit bzw. einem fehlenden Wort; erwartet Exit-Code ≠ 0, '
      'die unverfälschte Kontrollprobe Exit-Code 0. Einzelergebnisse in Abschnitt 10 (Zeilen `K9`).')
    A('')
    A('Mutationstest (`ap19_mut.py`): %s Mutationen an Kopien der drei RTL-Dateien, je Mutation NCO-Satz + Kurzsätze '
      '`sbasic`/`srt`/`sext`. Erkannt: %s, unerkannt: %s (%s), Fehler beim Übersetzen: %s; unverändertes RTL besteht alle vier Läufe: %s.'
      % (g(mm, 'N_MUT'), g(mm, 'N_KILLED'), g(mm, 'N_SURVIVED'), g(mm, 'SURVIVORS'), g(mm, 'N_ERROR'), 'ja' if g(mm, 'BASE_OK') == '1' else 'NEIN'))
    A('')
    A('| Mutation | erkannt von |')
    A('|---|---|')
    for k in mm:
        if k.startswith('MUT_') and k != 'MUT_keine':
            A('| `%s` | %s |' % (k[4:], mm[k]))
    A('')
    A('## 7. Schnittstellen')
    A('')
    A('```')
    A('hnap_nco #(ROM_FILE = "sin1024.hex")')
    A('  clk, rst')
    A('  in_set, in_theta[31:0]      Phase aus in_theta statt aus dem Akkumulator (ohne in_valid: Akkumulator laden)')
    A('  dtheta[31:0]                Frequenzwort s32')
    A('  in_valid, in_ready          Übernahme bei beiden = 1; in_ready im Ruhezustand und im letzten Rechentakt')
    A('  in_up                       0 = mix_down (y = x·e^-jθ), 1 = mix_up')
    A('  in_bypass                   1 = y = x; die Phase läuft weiter')
    A('  in_i, in_q [15:0]           s16.15')
    A('  out_valid, out_i, out_q     7 Takte nach der Übernahme, ein Takt, kein Gegendruck')
    A('  out_theta, out_idx[9:0], out_sin, out_cos   Phase, Tabellenindex, ROM-Werte desselben Abtastwerts')
    A('  theta[31:0]                 Akkumulator = Phase des nächsten Abtastwerts')
    A('')
    A('hnap_rx_ringbuf #(TW = 32)')
    A('  clk, rst')
    A('  smp_stb, t_abs[TW-1:0], in_i, in_q [15:0]   Schreiben an Adresse t_abs[7:0]')
    A('  rd_addr[7:0] -> rd_i, rd_q [15:0]           Leselatenz 1 Takt, read-first')
    A('  t_wr[TW-1:0]                                t_abs + 1 des letzten Schreibens (nach Reset 0)')
    A('')
    A('hnap_rx_load #(TW = 32, DW = 24, ROM_FILE = "sin1024.hex")     (enthält eine hnap_nco-Instanz)')
    A('  clk, rst')
    A('  job_valid, job_ready        Übernahme bei beiden = 1; job_ready nur im Ruhezustand')
    A('  job_end[TW-1:0]             Index des letzten Fensterwerts (Fenster = job_end-63 … job_end)')
    A('  job_mix_en                  1 = mischen mit θ(t) = job_theta + job_dtheta·(t − job_nref)')
    A('  job_nref[TW-1:0], job_theta[31:0], job_dtheta[31:0]')
    A('  job_fft                     1 = an hnap_fft64 (wartet auf fft_busy = 0, fft_start mit dem 64. Wert); 0 = nur out_raw_valid')
    A('  job_norm                    1 = Blockexponent e (rx_frontend.load_window), gemischt wird x << e')
    A('  job_from_en, job_mix_from[TW-1:0]   1 = mischen nur für t >= job_mix_from')
    A('  rb_addr[7:0], rb_i, rb_q, rb_t_wr[TW-1:0]   zum Ringpuffer')
    A('  fft_busy; out_fft_valid, out_raw_valid, out_idx[5:0], out_re, out_im [DW-1:0], fft_start')
    A('  busy, done (ein Takt)')
    A('  res_energy[37:0]            Σ i² + q² der 64 Rohwerte')
    A('  res_exp[3:0]                Blockexponent (0 ohne job_norm)')
    A('  res_ok                      alle 64 Werte waren beim Lesen geschrieben und nicht überschrieben')
    A('  res_theta_next[31:0]        job_theta + job_dtheta·(job_end + 1 − job_nref)')
    A('```')
    A('')
    A('Simulation: `ROM_FILE` muss vom Arbeitsverzeichnis aus gültig sein (iverilog: `-P<tb>.ROM_FILE=\\"/abs/pfad/rtl/rom/sin1024.hex\\"`), '
      'wie `TW_FILE` bei `hnap_fft64`.')
    A('')
    A('## 8. Synthese (informativ, kein Abnahmekriterium)')
    A('')
    sr = os.path.join(HERE, 'synth_result.txt')
    if os.path.exists(sr):
        A('`make -C tb/ap19 synth` (Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns; Schätzung nach Synthese, '
          'nicht platziert):')
        A('')
        A('```')
        A(open(sr).read().rstrip())
        A('```')
        A('')
        A('`hnap_rx_load` enthält `hnap_nco`. Die Zahlen können älter sein als der Simulationslauf oben (eigenes Ziel).')
    else:
        A('Nicht gelaufen (`make -C tb/ap19 synth`).')
    A('')
    A('## 9. Abweichungen, OFFEN')
    A('')
    A('Abweichungen und Präzisierungen gegenüber ARCH §5.4/§6.1/§6.3/§6.5 stehen in `docs/abweichungen/ap19.md` '
      '(C1 NCO-Schnittstelle und 6 statt 4 Takte, C2 Ringpuffer, C3 Auftrag des Laders mit `n_ref`/`θ_ref` statt `θ_start`, '
      'C4 Ergänzungen nach AP-M3, C5 Prüfbetrieb „angehalten“). ARCH und PLAN wurden nicht editiert, das Model nicht geändert.')
    A('')
    A('OFFEN:')
    A('')
    A('1. **Abhängigkeit von AP-M3.** `job_norm`, `job_from_en` und die Rohausgabe folgen `rx_frontend.load_window` im oben '
      'genannten Stand; AP-M3 war beim Lauf nicht abgenommen. Ändert AP-M3 die Definition (Exponent, `mix_from`), schlägt K11 '
      'fehl und `hnap_rx_load` ist nachzuziehen. Die Plan-Kriterien (K1–K5) hängen daran nicht.')
    A('2. **ARCH nachziehen:** Auftrag des Laders (§6.5: `{n_end[7:0], mix_en, θ_start, Δθ}`), Zeit des NCO (§6.3: 4 Takte), '
      'DSP-Bedarf (§7: `hnap_nco` 1 + Energie im Lader 1, nach Synthese bestätigt; die 5 DSP der Zeile gelten laut ARCH §6.1 für `hnap_sync`).')
    A('3. **Indexbreite.** Model und RTL rechnen mit 32-bit-Abtastindizes; `hnap_timebase` liefert `t_abs[47:0]`. Der '
      'Auftraggeber (AP-24/AP-27) schließt die unteren 32 bit an. Alle Vergleiche sind Differenzen modulo 2^32 und setzen '
      'Abstände unter 2^31 Abtastwerten voraus (2,3 Stunden bei 256 kS/s). Nicht gegen `hnap_timebase` simuliert.')
    A('4. **Nach Reset/Neustart der Zeitbasis** gilt `t_wr` = 0 und der Ring behält seinen alten Inhalt; `res_ok` kann dann '
      'für Fenster vor dem ersten Schreiben 1 sein (das Model verhält sich gleich). Der Auftraggeber darf erst Fenster '
      'anfordern, deren 64 Werte seit dem Reset geschrieben wurden (die Referenz wertet frühestens nach 64 Abtastwerten aus).')
    A('5. **Echtzeit-Budget des Auftraggebers.** Lader + FFT brauchen 937 Takte je Fenster, bei 128 Takten je Abtastwert '
      'also gut 7 Abtastwerte. Folgen von Aufträgen auf aufeinanderfolgenden Abtastwerten (Detektion, S0a) stauen sich; '
      'gemessener Rückstau im Testsatz siehe Abschnitt 5. Die Schranke für die echte Auftragsfolge von `hnap_sync` '
      'ist Sache von AP-24/AP-27; `res_ok` = 0 meldet ein zu spät gelesenes Fenster.')
    A('6. **Fensterlänge** ist fest 64 (das Model erlaubt 1…256); andere Längen braucht nach ARCH kein Auftraggeber.')
    A('7. **Synthese** nur out-of-context geschätzt; ob Vivado das ROM als RAMB18 und die Fensterkopie als verteiltes RAM '
      'ableitet, steht in Abschnitt 8, Timing im Gesamtentwurf ist offen.')
    A('')
    A('## 10. Einzelprüfungen (`build/checks.txt`)')
    A('')
    A('```')
    L.extend(checks)
    A('```')
    with open(out, 'w') as f:
        f.write('\n'.join(L) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
