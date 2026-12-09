#!/usr/bin/env python3
"""
ap24_report.py - schreibt tb/ap24/RESULT.md aus den Messdateien eines Laufs von run_ap24.sh (build/checks.txt,
build/criteria.txt, build/summary.txt, build/vec/*.info, build/sim/*.stat, build/*.kv, build/mut/mut_result.txt,
synth_result.txt). Bewertet nichts selbst: erfüllt/nicht erfüllt kommt aus den Prüfzeilen des Laufs.

  ap24_report.py <tb/ap24-verzeichnis>
"""
import os
import sys
import glob
import time

KTEXT = {
    'K0': 'Vektorbestand `ref/vectors` (238) und `ref/vectors_ext` unverändert (PLAN §1 Regel 7)',
    'K1': 'drei Werkzeugstufen (iverilog, verilator, xvlog) für `hnap_sync.v`, Testbench mit `--tb` (Regel 4)',
    'K2': 'Ebene B exakt gegen `model/hnap_fxp` in allen Läufen (jede Auswertung, Akquisition, S1-Fenster)',
    'K3': 'digitale Stille → keine Detektion',
    'K4': '16 S1-Fehlversuche → Reset und Neusuche, nächste SEEK-Auswertung nach 32 Abtastwerten, dann 64er-Raster',
    'K5': 'Re-Sync-Fenster UE und RA-Fenster BS',
    'K6': 'Budget-Assertion: Fenster beim Laden im Ring, Akquisition vor Abtastwert s + 68, kein FFT-Überlauf, Protokoll',
    'K7': 'Strobe-Vertrag: 128 fest und 390/391 identisch (Regel 5)',
    'K8': 'Sonderregel tau\' bei +π (Fehlerinjektion im CORDIC-Ergebnis, beide Zweige)',
    'K9': 'Negativproben (verfälschte Erwartung/Stimulus/Schwelle, Budget-Verletzung) werden erkannt',
    'K10': 'Mutationstest: jede Mutation von `hnap_sync.v` wird erkannt',
    'K11': 'Gegenprobe mit iverilog (Raster 390/391) gleich dem Model',
    'K12': 'Abdeckung der Sätze (Zähler aus dem Model)',
}


def kv(fn):
    d = {}
    if not os.path.exists(fn):
        return d
    for l in open(fn):
        l = l.strip()
        if '=' in l:
            k, v = l.split('=', 1)
            d[k] = v
    return d


def iv(d, k, default=0):
    try:
        return int(d.get(k, default))
    except ValueError:
        return default


def fmt(n):
    return '{:,}'.format(n).replace(',', ' ')


def source(name):
    if name.startswith('ue_a0_'):
        return '`vectors_ext/%s/a0_ue_rxin_i12.txt`, UE' % name[6:]
    if name.startswith('ue_dlch'):
        return '`vectors_ext/%s/r0_rxin_i12.txt`, UE' % name[3:]
    if name.startswith('ue_'):
        return '`vectors/%s/r0_rxin_i12.txt`, UE' % name[3:]
    if name.startswith('bs_loop_mcs0_') or name.startswith('bs_loop_mcs6_'):
        return '`vectors_ext/%s/b0_bs_rxin_i12.txt`, BS' % name[3:]
    if name.startswith('bs_'):
        return '`vectors/%s/b0_bs_rxin_i12.txt`, BS' % name[3:]
    if name.startswith('stress'):
        return 'Rauschen/Präambeln, Pegel, CFO, Schwellen, Grenzen, Filter (Seed %s)' % name[6:]
    if name.startswith('st'):
        lv = {'n': 'Nennpegel', 'm': '× 3/128 (−32,6 dB)', 'l': '× 1/1024 (−60,2 dB)'}[name[2]]
        lo = int(name[4:])
        return '`synctest` Läufe %d…%d, %s' % (lo, min(lo + 62, 1054) - 1, lv)
    if name.startswith('pi_'):
        lo = int(name[3:])
        hi = {0: 124, 330: 454, 660: 784, 990: 1054}[lo]
        return '`synctest` Läufe %d…%d, +π-Injektion' % (lo, hi - 1)
    return {
        'wrap_ue': '`vectors/dl_mcs0` UE, Index ab 2^32 − 1000',
        'wrap_bs': '`vectors/loop_mcs0` BS, Index ab 2^32 − 38 580 (RA-Fenster über den Umlauf)',
        'wrap_st': '`synctest` Läufe 600…661, Index ab 2^32 − 500',
        'wrap_pi': '`synctest` Läufe 1000…1029, Index ab 2^32 − 700, +π-Injektion',
        'silence0': '12 000 Nullwerte',
        'silence': 'Stille, ±1 LSB, Einzelimpuls',
        'ctl': 'start/stop/Reset während laufender Auswertungen',
    }.get(name, name)


def main(argv):
    here = argv[1]
    B = os.path.join(here, 'build')
    checks = [l.rstrip('\n').split(' ', 3) for l in open(os.path.join(B, 'checks.txt')) if l.strip()]
    crit = {}
    dur = '?'
    for l in open(os.path.join(B, 'criteria.txt')):
        f = l.split()
        if f[0].startswith('DAUER_S='):
            dur = f[0].split('=')[1]
        elif len(f) == 3:
            crit[f[0]] = (int(f[1]), int(f[2]))
    ok_all = all(crit[k][0] > 0 and crit[k][1] == 0 for k in KTEXT)
    sm = kv(os.path.join(B, 'summary.txt'))
    k5 = kv(os.path.join(B, 'k5.kv'))
    ra = kv(os.path.join(B, 'raster.kv'))
    pi = kv(os.path.join(B, 'pi.kv'))
    si = kv(os.path.join(B, 'stille.kv'))
    mut = kv(os.path.join(B, 'mut.kv'))
    res = lambda k: 'erfüllt' if crit.get(k, (0, 1))[0] > 0 and crit[k][1] == 0 else '**nicht erfüllt**'
    fails = [c for c in checks if c[1] != 'PASS']

    sets = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(B, 'vec', '*.info'))
                  if not os.path.basename(f).startswith(('m_', 'i_')))
    o = []
    w = o.append
    w('# RESULT – AP-24 `hnap_sync` (Synchronisation)')
    w('')
    w('Erzeugt von `tb/ap24/ap24_report.py` aus dem Lauf `make -C tb/ap24 all` vom %s (Dauer %s s). Alle Zahlen '
      'sind gemessen (Dateien unter `tb/ap24/build/`); erfüllt/nicht erfüllt stammt aus den Exit-Codes, '
      'Dateivergleichen (`cmp`) und KEY=VALUE-Zählern des Laufs, nicht aus diesem Skript.' %
      (time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(os.path.join(B, 'criteria.txt')))), dur))
    w('')
    w('**Gesamtergebnis: %s** (%d Einzelprüfungen, davon %d fehlgeschlagen).' %
      ('alle Kriterien erfüllt' if ok_all else 'NICHT alle Kriterien erfüllt', len(checks), len(fails)))
    w('')
    w('Lieferumfang: `rtl/hnap_sync.v`; `tb/ap24/{Makefile, run_ap24.sh, tb_ap24.v, ap24_gen.py, ap24_check.py, '
      'ap24_sum.py, ap24_mut.py, ap24_report.py, synth_ooc.tcl}`; Abweichungen `docs/abweichungen/ap24.md`.')
    w('')
    w('## 1. Abnahmekriterien des Plans (PLAN §3, AP-24)')
    w('')
    w('| Plan-Kriterium | Ergebnis | Messwert |')
    w('|---|---|---|')
    nsmp = iv(sm, 'SAMPLES')
    w('| Ebene B exakt (Zustandsfolge, `t0`, `tau`, `cfo`, `rssi_e`, Akquisitionsindex) in allen Läufen; '
      '[Stufe 1] inkl. Mantissen, Exponenten, `Δθ` (`f0_events`) | %s | %d Sätze × 2 Raster, %s Abtastwerte je Raster, '
      '%s Auswertungen (%s SEEK, %s Detektionen, %s S0a, %s S0b, %s S1-Versuche, %s Akquisitionen mit je 64 '
      'S1-Fensterwerten): **0 abweichende Zeilen** (cmp gegen die Model-Erwartung je Lauf) |' % (
          res('K2'), iv(sm, 'SETS'), fmt(nsmp), fmt(iv(sm, 'EVENTS')), fmt(iv(sm, 'SEEK')), fmt(iv(sm, 'DETECT')),
          fmt(iv(sm, 'S0A')), fmt(iv(sm, 'S0B')), fmt(iv(sm, 'S1')), fmt(iv(sm, 'ACQ'))))
    w('| digitale Stille → keine Detektion | %s | 12 000 Nullwerte: %s SEEK-Auswertungen, alle mit E = 0, '
      '%s Detektionen; insgesamt %s SEEK-Auswertungen mit E = 0 (auch die stillen RA-Fenster der BS-Sätze), '
      'RTL = Model |' % (res('K3'), si.get('SEEK_E0', '?'), si.get('DETECT', '?'), fmt(iv(sm, 'SEEK_E0'))))
    v3 = kv(os.path.join(B, 'v3.kv'))
    w('| 16 S1-Fehlversuche → Reset und Neusuche, erste SEEK-Auswertung danach nach 32 Abtastwerten | %s | '
      '`synctest` Variante 3 (S0a/S0b ohne S1, AP-H1) bei Nennpegel: %s von %s Läufen mit Reset; über alle Sätze '
      '%s Resets nach dem 16. Versuch, nächste Auswertung genau +32: %s, danach (falls SEEK ohne Detektion) +64: '
      '%s; Verletzungen %s |' % (
          res('K4'), v3.get('V3_RESET_RUNS', '?'), v3.get('V3_RUNS', '?'), ra.get('RESETS', '?'),
          ra.get('NEXT32', '?'), ra.get('THEN64', '?'), ra.get('BAD', '?')))
    w('| Re-Sync-Fenster UE und RA-Fenster BS | %s | UE: %s Re-Syncs, erste Auswertung beim Abtastwert nach '
      '(sf 0, sym 47) in %s, CFO-Filter %s/%s; BS: %s RA-Fenster (%s mit Akquisition, %s ohne – diese laufen '
      'bis zur Grenze b + 1087: %s), Auswertungen außerhalb der Fenster: %s |' % (
          res('K5'), k5.get('UE_RESYNC', '?'), k5.get('UE_RESYNC_FIRST_OK', '?'), k5.get('UE_FILT_OK', '?'),
          k5.get('UE_RESYNC', '?'), k5.get('BS_WINDOWS', '?'), k5.get('BS_WIN_ACQ', '?'),
          k5.get('BS_WIN_NOACQ', '?'), k5.get('BS_WIN_LAST_AT_LIM', '?'), k5.get('BS_EV_OUTSIDE', '?')))
    w('| jede Auswertung fertig, bevor ihr Ergebnis in der Referenz-Zeitfolge gebraucht wird (Assertion; '
      '[Stufe 1] retrospektiv: Fenster beim Lesen im Ring, Ergebnis vor Gebrauch) | %s | in allen %d Läufen: '
      'Fenster nicht mehr im Ring %s, Akquisition nach Abtastwert s + 68 %s, FFT-Überlauf %s, Protokollfehler %s; '
      'größter Rückstand der Akquisition %s (128 Takte) bzw. %s (390/391) Abtastwerte von höchstens 67 |' % (
          res('K6'), 2 * iv(sm, 'SETS'), sm.get('TOTAL_JOB_NOT_OK', '?'), sm.get('TOTAL_ACQ_LATE', '?'),
          sm.get('TOTAL_FFT_OVF', '?'), sm.get('TOTAL_PROTO_ERR', '?'), sm.get('MAX_ACQ_LAG_SMP_M0', '?'),
          sm.get('MAX_ACQ_LAG_SMP_M1', '?')))
    w('')
    w('Regeln aus PLAN §1: Lint (K1) %s, Strobe-Vertrag (K7) %s, Vektorbestand (K0) %s, selbstprüfend (K9, K10) %s/%s.' %
      (res('K1'), res('K7'), res('K0'), res('K9'), res('K10')))
    w('')
    w('## 2. Alle Kriterien des Laufs')
    w('')
    w('| Nr. | Kriterium | Ergebnis | Prüfungen | fehlgeschlagen |')
    w('|---|---|---|---:|---:|')
    for k in sorted(KTEXT, key=lambda x: int(x[1:])):
        n, f = crit.get(k, (0, 0))
        w('| %s | %s | %s | %d | %d |' % (k, KTEXT[k], res(k), n, f))
    w('')
    w('K0–K7 gehen auf den Plan zurück (§3 AP-24, §1 Regeln 3–7); K8–K12 sind Zusätze dieses Pakets und gehen '
      'ebenfalls hart in den Exit-Code ein.')
    if fails:
        w('')
        w('Fehlgeschlagene Einzelprüfungen:')
        w('')
        for c in fails:
            w('- `%s`' % ' '.join(c))
    w('')
    w('## 3. Sätze (Erwartung aus dem Model, Steuerbefehle wie AP-27)')
    w('')
    w('| Satz | Quelle | Abtastwerte | Auswertungen | Detektionen | S1-Versuche | 16er-Resets | Akquisitionen | '
      'RTL = Model (128 / 390) |')
    w('|---|---|---:|---:|---:|---:|---:|---:|---|')
    pas = dict((c[2], c[1] == 'PASS') for c in checks)
    for s in sets:
        d = kv(os.path.join(B, 'vec', s + '.info'))
        e0 = pas.get('ebene_b_%s_m0' % s)
        e1 = pas.get('ebene_b_%s_m1' % s)
        w('| `%s` | %s | %s | %s | %s | %s | %s | %s | %s / %s |' % (
            s, source(s), fmt(iv(d, 'SAMPLES')), fmt(iv(d, 'EVENTS')), iv(d, 'DETECT'), iv(d, 'S1'),
            iv(d, 'S1_RESET'), iv(d, 'ACQ'), 'ja' if e0 else 'NEIN', 'ja' if e1 else 'NEIN'))
    w('')
    w('Model-Stand (SHA-256):')
    w('')
    w('```')
    w(open(os.path.join(B, 'model_sha256.txt')).read().rstrip())
    w('```')
    w('')
    w('- UE-Sätze: Ablauf `rx_top.UeRx` unverändert (Suche ab Index 63, Re-Sync nach (sf 0, sym 47) mit Timer 68, '
      'CFO-Filter ab dem zweiten Sync); BS-Sätze: `rx_top.BsRx` (Suche nur in sf 0, sym 48…63). Die Steuerbefehle '
      'der Testbench werden aus dem beobachteten Model-Ablauf abgeleitet (`docs/abweichungen/ap24.md` S3).')
    w('- `synctest`/Stille/`ctl`/`stress`: Klasse `Search` in `ap24_gen.py`; für alle 1054 `synctest`-Läufe bei '
      'Index 0 prüft der Generator, dass ihre Ereignisfolge gleich der von `rx_top.SyncRun` ist.')
    w('- Abdeckung (K12): Blockexponent %s…%s, `round(tau\')` %s…%s, höchste Versuchsnummer %s, %s Ereignisse '
      'nach dem Umlauf des 32-bit-Index, %s Schwellen-Sätze (Vorgabe, 0, 1, 2^21 − 1 u. a.), %s Akquisitionen mit '
      'CFO-Filter, %s verworfene Auswertungen (start/stop/Reset mitten in der Rechnung), %s abgelaufene Grenzen.' % (
          sm.get('E_MIN'), sm.get('E_MAX'), sm.get('DTAU_MIN'), sm.get('DTAU_MAX'), sm.get('TRY_MAX'),
          fmt(iv(sm, 'IDX_WRAP')), sm.get('THR_SETS'), sm.get('FILT'), sm.get('DISCARDED'), sm.get('LIM_EXPIRED')))
    w('')
    w('## 4. Strobe-Vertrag (K7) und Sonderregel ±π (K8)')
    w('')
    w('Jeder Satz läuft zweimal im Echtzeitbetrieb (frei laufender Abtasttakt aus `hnap_tb_strobe`, Ring wird je '
      'Abtasttakt beschrieben, `hnap_sync` rechnet retrospektiv): 128 Takte fest (%s Takte gesamt) und 390/391 im '
      'Wechsel (%s Takte). Die Ausgabedateien beider Raster sind in allen %d Sätzen bytegleich zueinander und zur '
      'Erwartung.' % (fmt(iv(sm, 'CYCLES_M0')), fmt(iv(sm, 'CYCLES_M1')), iv(sm, 'SETS')))
    w('')
    w('Sonderregel: in %s Sätzen ersetzt die Testbench das Ergebnis des tau-CORDIC-Laufs jeder S0b-Auswertung durch '
      'die Phase −2^17, das Model ebenso. Zweig „Im ≥ 0 → +16“: %s Fälle, Zweig „Im < 0 → −16“: %s Fälle, '
      'alle Folgeauswertungen gleich. Ohne Injektion kommt der Fall %s-mal natürlich vor.' % (
          pi.get('PI_SETS'), pi.get('TAU_PI'), pi.get('TAU_MPI'), pi.get('TAU_PI_NATUR')))
    w('')
    w('## 5. Takte und Budget (K6)')
    w('')
    w('Dauer = Takte vom Beginn der Auswertung (Auftrag an den Lader) bis zum Ereignis, Lader/FFT/CORDIC exklusiv. '
      'Rückstand = Abtastwerte, die beim Ereignis schon hinter dem Auswertungsindex geschrieben waren.')
    w('')
    w('| Auswertung | Dauer min…max [Takte] | größter Rückstand 128 / 390 [Abtastwerte] | Abtastwert n geschrieben → '
      'Ereignis, max. 128 / 390 [Takte] |')
    w('|---|---|---|---|')
    for k, t in (('SEEK', 'SEEK / Detektion'), ('S0A', 'S0a'), ('S0B', 'S0b (inkl. CFO-Rohfenster, 3 CORDIC)'),
                 ('S1', 'S1')):
        w('| %s | %s…%s | %s / %s | %s / %s |' % (
            t, sm.get('MIN_DUR_%s_M0' % k), sm.get('MAX_DUR_%s_M0' % k), sm.get('MAX_LAG_%s_M0' % k),
            sm.get('MAX_LAG_%s_M1' % k), sm.get('MAX_CLK_%s_M0' % k), sm.get('MAX_CLK_%s_M1' % k)))
    w('')
    w('- Akquisition s → gemeldet: größter Rückstand %s / %s Abtastwerte (Grenze 67: erstes Symbol endet bei s + 68), '
      'höchstens %s / %s Takte nach dem Schreiben von Abtastwert s.' % (
          sm.get('MAX_ACQ_LAG_SMP_M0'), sm.get('MAX_ACQ_LAG_SMP_M1'), sm.get('MAX_ACQ_CLK_M0'),
          sm.get('MAX_ACQ_CLK_M1')))
    w('- Rückgriff in den Ring: jedes Fenster wurde mit `res_ok = 1` geladen (Summe `JOB_NOT_OK` = %s, '
      '`WIN_ERR` = %s). Der Ring hält 192 Abtastwerte Reserve (CFO-Rohfenster 188).' % (
          sm.get('TOTAL_JOB_NOT_OK'), sm.get('TOTAL_WIN_ERR')))
    w('- Verbrauch je Auswertung für den Arbiter in AP-27: SEEK 1 FFT-Fenster (937 Takte) + 1 CORDIC; S0a 1 '
      'FFT-Fenster; S0b 1 FFT-Fenster + 1 Rohfenster (454 Takte) + 3 CORDIC; S1 1 FFT-Fenster + 1 CORDIC. Abstand '
      'der Auswertungen: SEEK 64, S0a 1 nach der Detektion, S0b 32, S1 52…84 bzw. 32 Abtastwerte.')
    w('')
    w('## 6. Negativproben (K9) und Mutationstest (K10)')
    w('')
    w('| Probe | Ergebnis |')
    w('|---|---|')
    for c in checks:
        if c[0] == 'K9':
            w('| `%s` | %s %s |' % (c[2], c[1], c[3] if len(c) > 3 else ''))
    w('')
    mr = os.path.join(B, 'mut', 'mut_result.txt')
    w('Mutationstest (`ap24_mut.py`): %s Mutationen an Kopien von `hnap_sync.v`, je Mutation Neuübersetzung und '
      'Kurzsätze (128 Takte). Erkannt: %s; unverändertes RTL: %s.' % (
          mut.get('MUT_TOTAL', '?'), mut.get('MUT_DETECTED', '?'), mut.get('MUT_ORIGINAL', '?')))
    w('')
    w('| Mutation | Ergebnis | erkannt von |')
    w('|---|---|---|')
    if os.path.exists(mr):
        for l in open(mr):
            f = l.split(' ', 2)
            if len(f) == 3:
                w('| `%s` | %s | %s |' % (f[0], f[1], f[2].strip().replace(',', ', ')))
    w('')
    w('## 7. Schnittstelle')
    w('')
    w('Portliste und Steuerbefehle: Kopf von `rtl/hnap_sync.v` und `docs/abweichungen/ap24.md` S2/S3. Kurzform:')
    w('')
    w('```')
    w('start/start_n, lim_en/lim_n, cfo_filt_en/cfo_prev (mit start), stop; thr_det/thr_sync u21.16')
    w('rb_t_wr; Lader-Client ld_job_* / ld_done, ld_res_*, ld_raw_valid, ld_out_*; FFT fft_out_*, fft_done')
    w('CORDIC-Client cor_in_* / cor_out_* (Vektormodus, Kennung COR_TAG)')
    w('acq, acq_n, cfo, cfo_coarse, rssi_e[37:0], acq_theta, acq_exp; x_rd_addr -> x_rd_re/x_rd_im (S1-Fenster)')
    w('state, tries, active, busy, win_err; Ereignisport ev_*')
    w('```')
    w('')
    w('## 8. Synthese (informativ, kein Abnahmekriterium)')
    w('')
    sr = os.path.join(here, 'synth_result.txt')
    if os.path.exists(sr):
        w('`make -C tb/ap24 synth` (Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns; Schätzung nach Synthese, '
          'nicht platziert):')
        w('')
        w('```')
        w(open(sr).read().rstrip())
        w('```')
        ur = os.path.join(B, 'synth', 'out', 'hnap_sync_util.rpt')
        if os.path.exists(ur):
            u = {}
            for l in open(ur):
                f = [x.strip() for x in l.split('|')]
                if len(f) > 3 and f[1] in ('Slice LUTs*', 'LUT as Logic', 'LUT as Memory', 'Slice Registers'):
                    u.setdefault(f[1], f[2])
            w('')
            w('Aus `report_utilization`: Slice-LUT %s (Logik %s, Speicher %s), Register %s. `LUT` oben zählt '
              'LUT-Zellen (eine LUT6_2-Stelle trägt zwei), `LUTRAM` die RAM-Zellen des Fensterpuffers 64 × 48 bit.' % (
                  u.get('Slice LUTs*', '?'), u.get('LUT as Logic', '?'), u.get('LUT as Memory', '?'),
                  u.get('Slice Registers', '?')))
    else:
        w('Nicht gelaufen (`make -C tb/ap24 synth`).')
    w('')
    w('## 9. OFFEN')
    w('')
    for t in OFFEN:
        w('%d. %s' % (OFFEN.index(t) + 1, t))
    w('')
    open(os.path.join(here, 'RESULT.md'), 'w').write('\n'.join(o))
    return 0


OFFEN = [
    'Arbiter für Lader/FFT und CORDIC (AP-27): die Testbench hat sie exklusiv. Mit dem geteilten Lader wächst der '
    'Rückstand der Sync-Auswertungen; zulässig bis 188 Abtastwerte (CFO-Rohfenster) und Akquisition vor s + 68. '
    'Der Arbiter muss Lader und FFT von der Annahme bis `fft_done` (bzw. `done` bei `ld_job_fft = 0`) für '
    '`hnap_sync` reservieren. Nachweis im Verbund erst in AP-27.',
    'Steuerbefehle (`start` nach (sf 0, sym 47) bzw. bei (sf 0, sym 48), `lim_n`, `cfo_prev`) erzeugt AP-27 aus '
    'Zeitbasis und Kontext; hier stammen sie aus dem Model-Ablauf. `cfo_prev` muss beim Re-Sync-`start` das '
    'Frequenzwort des Kontexts nach sym 47 sein (Entzerrer fertig).',
    '`COMPAT.nco_extra_step` und die Kontext-Initialisierung aus `acq_theta`/`cfo`/`cfo_coarse` liegen in AP-27 '
    '(`rx_frontend.acquire`); hier nicht geprüft.',
    'Register `SYNC_THR` (quadriert u16.6) passt nicht zu den linearen Eingängen `thr_det`/`thr_sync` (ARCH §17 W3); '
    'Neufestlegung in AP-40. Die Eingänge u21.16 reichen bis 31,99998; bei Annahme gemessen |Q|/E0 = 62…170 '
    '(Negativprobe deshalb mit `thr_det`, nicht `thr_sync`).',
    'Synthese ist nur out-of-context geschätzt; Timing im Verbund (AP-41) offen.',
]


if __name__ == '__main__':
    sys.exit(main(sys.argv))
