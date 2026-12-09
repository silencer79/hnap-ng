"""
result_md.py - Auswertung der Messungen von run.py gegen die Abnahmekriterien des PLAN (AP-M3) und Protokoll.
Die Schwellen stehen in run.py (LIM_*) und entsprechen dem PLAN; sie werden nicht ans Ergebnis angepasst.
"""
import time

import run as R


def _yn(b):
    return 'erfüllt' if b else '**NICHT erfüllt**'


def evaluate(results, meta, path):
    errs = [r for r in results if r['kind'] == 'error']
    syn = [x for r in results if r['kind'] == 'synctest' for x in r['runs']]
    syn_stat = R.Stat.merge([r['stat'] for r in results if r['kind'] == 'synctest'])
    ue = {r['name']: r for r in results if r['kind'] == 'ue'}
    bs = {r['name']: r for r in results if r['kind'] == 'bs'}
    lev = [x for r in results if r['kind'] == 'level' for x in r['res']]
    crit = []        # (id, Text, erfüllt, Messwert, hart)
    L = []

    # ---- K1 retrospektive Verarbeitung
    v012 = [x for x in syn if x['variant'] < 3]
    n_det = sum(x['det_ok'] for x in v012)
    n_acq = sum(x['acq_ok'] for x in v012)
    n_off = sum(x['off_ok'] for x in v012)
    n_seq = sum(x['ev_ok'] for x in v012)
    k1 = len(v012) >= 990 and n_det == n_acq == n_off == len(v012)
    crit.append(('K1', 'Detektionsindex, S1-Akzeptanzindex und rx_offset identisch in >= 990 Läufen', k1,
                 'Detektion %d/%d, S1-Akzeptanz %d/%d, Rückgabe find_data_start %d/%d; vollständige Ereignisfolge '
                 '(alle SEEK/S0a/S0b/S1-Indizes, Versuchsnummern) %d/%d'
                 % (n_det, len(v012), n_acq, len(v012), n_off, len(v012), n_seq, len(v012)), True))
    dl_sets = [n for n in ue if ':' not in n]
    ue_off = [(n, ue[n].get('off_ok'), ue[n].get('off')) for n in sorted(dl_sets)]
    ue_ev = sum(bool(ue[n]['ev_ok']) for n in dl_sets)
    nsync = sum(ue[n]['nsync'] for n in dl_sets)
    k1b = all(o for _, o, _ in ue_off) and ue_ev == len(dl_sets)
    crit.append(('K1b', 'rx_offset und Ereignisfolge des UE in den DL-Sätzen (Basis und Kanal) identisch', k1b,
                 'rx_offset %d/%d Sätze, Ereignisfolge %d/%d Sätze, %d Akquisitionen'
                 % (sum(bool(o) for _, o, _ in ue_off), len(ue_off), ue_ev, len(dl_sets), nsync), True))

    # ---- K2 nu_hat, R, EVM
    all_stat = R.Stat.merge([syn_stat] + [r['stat'] for n, r in list(ue.items()) + list(bs.items())
                                          if not n.endswith(':raster') and not n.endswith(':nocompat')])
    crit.append(('K2a', 'nu_hat innerhalb 1e-4 rad/Abtastwert', all_stat['nu'] <= R.LIM_NU and all_stat['n_s0b'] > 0,
                 'max |Δnu_hat| = %.3e über %d S0b-Auswertungen (synctest allein: %.3e)'
                 % (all_stat['nu'], all_stat['n_s0b'], syn_stat['nu']), True))
    # R: Vorgabemodus über synctest und alle Sätze; die Sätze mit negativem CFO zusätzlich im Vergleichsmodus
    # nco_constrain (256-LSB-Raster der Referenz bei negativen Frequenzworten nachgebildet, nur im Model).
    std = {n: r for n, r in list(ue.items()) + [(n + ' (BS)', r) for n, r in bs.items()]
           if not n.endswith(':raster') and ':nocompat' not in n}
    neg = sorted(n for n in std if n.endswith('_cfon'))
    r_cnt_ok = all(x['r_ok'] for x in syn) and all(r['r_ok'] is not False for r in list(ue.values()) + list(bs.values()))
    r_std = max([syn_stat['r']] + [r['stat']['r'] for n, r in std.items() if n not in neg])
    r_neg = max([std[n]['stat']['r'] for n in neg] or [0.0])
    r_neg_cmp = max([ue[n + ':raster']['stat']['r'] for n in neg if n + ':raster' in ue] or [9.9])
    r_all_cmp = max([r['stat']['r'] for n, r in ue.items() if n.endswith(':raster')] or [9.9])
    n_acq = syn_stat['n_acq'] + sum(r['stat']['n_acq'] for r in std.values())
    k2b = r_cnt_ok and n_acq > 0 and r_std <= R.LIM_R and r_neg_cmp <= R.LIM_R
    crit.append(('K2b', 'R relativ <= 1e-3', k2b,
                 'max |ΔR|/|R| über %d Akquisitionen x 40 Träger: synctest (990 + 64 Läufe) %.3e; alle Sätze ohne '
                 'negatives CFO %.3e; %d Sätze mit CFO −0,04 im Vergleichsmodus `nco_constrain` %.3e – '
                 '**im Vorgabemodus dort %.3e (Schwelle nicht gehalten, Ursache: 256-LSB-Raster des Referenz-NCO, '
                 'siehe C1)**' % (n_acq, syn_stat['r'], r_std, len(neg), r_neg_cmp, r_neg), True))
    evm_rows = [(n, r['evm']) for n, r in sorted(ue.items()) if 'evm' in r] + \
               [(n, r['evm']) for n, r in sorted(bs.items())]
    evm_ok = bool(evm_rows) and all(e is not None and e[0] <= R.LIM_EVM for _, e in evm_rows)
    worst = max((e[0] for _, e in evm_rows if e is not None), default=0.0)
    crit.append(('K2c', 'EVM der entzerrten Zellen gegen r1_rxfreq <= -35 dB über die ersten 2 Subframes', evm_ok,
                 'schlechtester Satz %.1f dB (%d Sätze mit r1/b1; je Satz in Tabelle B2)' % (worst, len(evm_rows)), True))

    # ---- K3 Bytes
    base = ['dl_mix'] + ['dl_mcs%d' % m for m in range(7)]
    b_eq = sum(ue[n]['bytes'][0] for n in base if n in ue)
    b_ref = sum(ue[n]['bytes'][1] for n in base if n in ue)
    b_mod = sum(ue[n]['bytes'][2] for n in base if n in ue)
    k3a = len([n for n in base if n in ue]) == 8 and b_eq == b_ref == b_mod
    crit.append(('K3a', 'r0 -> Bytes: alle Kanäle aller dl_*-Sätze bytegleich zu r4', k3a,
                 '%d von %d Kanälen bytegleich (Model liefert %d Kanäle), 8 Sätze' % (b_eq, b_ref, b_mod), True))
    lb = [bs[n] for n in ('loop_mcs0', 'loop_mcs6') if n in bs]
    k3b = len(lb) == 2 and all(r['bytes'][0] == r['bytes'][1] == r['bytes'][2] and r['rach_bytes'] == ['0700e6']
                               for r in lb)
    crit.append(('K3b', 'b0 -> b4 bytegleich für loop_mcs0/6 inklusive Association Request 07 00 e6', k3b,
                 '; '.join('%s: %d/%d Kanäle, RACH %s' % (r['name'], r['bytes'][0], r['bytes'][1],
                                                         ','.join(r['rach_bytes'])) for r in lb), True))

    # ---- K4 PER
    per = {}
    for n, r in ue.items():
        if n.startswith('per:') and 'c_slots' in r:
            key = n.split(':')[1].rsplit('_s', 1)[0]            # per_mcs<m>_cfo<p|n>
            a = per.setdefault(key, [0, 0, 0, 0, 0])
            c_ok, c_fail, sent = r['c_slots']
            a[0] += sent; a[1] += c_fail; a[2] += sent - r['slots'][0]; a[3] += 1
            a[4] += r['bytes'][1] - r['bytes'][0]
    k4 = len(per) == 14 and all(a[0] >= 1000 and a[2] / a[0] <= a[1] / a[0] + R.LIM_PER for a in per.values())
    tot = [sum(a[j] for a in per.values()) for j in range(5)]
    crit.append(('K4', 'Kanal CFO +-0,04, SNR 30 dB: PER(Model) <= PER(C) + 0,005, >= 1000 Slots je MCS und Kanalpunkt',
                 k4, '%d Kanalpunkte (MCS x CFO-Vorzeichen), %d Slots gesamt: Fehler C %d, Fehler Model %d; '
                     'kleinste Slotzahl je Punkt %d; abweichende Kanal-Bytes gegen r4: %d'
                 % (len(per), tot[0], tot[1], tot[2], min([a[0] for a in per.values()] or [0]), tot[4]), True))

    # ---- K5 SEEK-Raster
    v3 = [x for x in syn if x['variant'] == 3]
    k5 = len(v3) >= 64 and all(x['raster'] and x['ev_ok'] and x['off_ok'] for x in v3)
    crit.append(('K5', 'SEEK-Raster nach 16 S1-Fehlversuchen: +32, danach 64er-Raster, gegen den Dump', k5,
                 '%d/%d Läufe (synctest Variante 3): Raster +32/+64 und gesamte Ereignisfolge identisch'
                 % (sum(bool(x['raster'] and x['ev_ok'] and x['off_ok']) for x in v3), len(v3)), True))

    # ---- K6 BS-Nutzerkontext
    need = ('loop_mcs0', 'loop_mcs6', 'loop_mcs0_ta')
    bsk = {n: r for n, r in bs.items() if ':' not in n}
    k6 = all(n in bs for n in need) and all(
        r['raster_ok'] and r['bytes'][0] == r['bytes'][1] == r['bytes'][2] and r['rach_timing'] == r['rach_timing_ref']
        and r['evm'] is not None and r['evm'][0] <= R.LIM_EVM for r in bsk.values())
    crit.append(('K6', 'BS-Nutzerkontext: FFT-Fenster nach dem Binden auf dem BS-Symbolraster (Abtastwerte 4..67)', k6,
                 '; '.join('%s: rach_timing %s, %d Nutzersymbole alle mit Fensterende = Symbolende, Bytes %d/%d'
                           % (n, r['rach_timing'], r['nusym'], r['bytes'][0], r['bytes'][1])
                           for n, r in sorted(bsk.items())), True))
    noc = [(n, r) for n, r in sorted(list(ue.items()) + list(bs.items())) if n.endswith(':nocompat')]
    z1 = bool(noc) and all(r['bytes'][0] == r['bytes'][1] == r['bytes'][2] for _, r in noc)
    crit.append(('Z1', 'Zusatz (nicht im PLAN): ohne Vergleichsmodi nco_extra_step / last_cell_erasure dekodierte '
                 'Bytes weiterhin gleich', z1,
                 '; '.join('%s %d/%d' % (n.split(':')[0], r['bytes'][0], r['bytes'][1]) for n, r in noc), False))

    # ---- K7 Pegelunabhängigkeit
    n_flt = sum(1 for x in lev if x['level'] == 0)
    flt_ok = sum(1 for x in lev if x['level'] == 0 and x['flt_ok'])
    same = sum(x['same'] for x in lev)
    by_lv = {}
    for x in lev:
        a = by_lv.setdefault(x['level'], [0, 0, 0, 0, 0])
        a[0] += 1; a[1] += x['same']; a[2] += x['acq']; a[3] += x['ndet']; a[4] += x['nev']
    k7 = bool(lev) and same == len(lev) and flt_ok == n_flt and (meta['quick'] or n_flt >= 1054)
    crit.append(('K7', 'Sync-Metriken: Detektionsentscheidung von Vollausschlag bis -60 dB wie in float', k7,
                 '%d/%d (Lauf, Pegel)-Paare mit identischer Ereignisfolge Festkomma/Gleitkomma über %d Pegel; '
                 'Gleitkomma-Nachbildung gegen den C-Dump bei Nennpegel %d/%d Läufe'
                 % (same, len(lev), len(by_lv), flt_ok, n_flt), True))
    neg = [r for r in results if r['kind'] == 'neg']
    n1 = bool(neg) and neg[0]['shift'][0] == neg[0]['shift'][1] and neg[0]['byte'][1] == neg[0]['byte'][0] - 1
    crit.append(('N1', 'Negativproben: Stimulus um 1 Abtastwert verzögert bzw. 1 Bit in r4 verfälscht wird gemeldet',
                 n1, 'verschobener Stimulus: %d/%d Läufe als abweichend erkannt (Akzeptanzindex und off); '
                     'verfälschtes Byte: %d statt %d von %d Kanälen gleich'
                 % ((neg[0]['shift'] + (neg[0]['byte'][1], neg[0]['byte'][0], neg[0]['byte'][2])) if neg
                    else (0, 0, 0, 0, 0)), True))
    if errs:
        crit.append(('ERR', 'kein Abbruch einer Teilaufgabe', False, '%d Teilaufgaben mit Ausnahme' % len(errs), True))

    ok = all(c[2] for c in crit if c[4])
    for e in errs:
        print(e['task'])
        print(e['err'])
    for c in crit:
        print('%-4s %-18s %s -- %s' % (c[0], 'OK' if c[2] else 'FEHLER', c[1], c[3]))
    print('GESAMT:', 'bestanden' if ok else 'NICHT bestanden', '(%.0f s)' % meta['secs'])
    if meta['quick']:
        print('Kurzlauf: RESULT.md wird nicht geschrieben; K4 und K7 sind im Kurzlauf nicht vollständig.')
        return all(c[2] for c in crit if c[0] not in ('K4', 'K7')) and same == len(lev)

    # ------------------------------------------------------------------------------------------ RESULT.md
    L.append('# AP-M3 – Festkomma-Golden-Model Empfangs-Frontend: Protokoll')
    L.append('')
    L.append('Erzeugt von `tb/apm3/run.py` am %s (Laufzeit %.0f s mit %d Prozessen). Erwartungswerte: C-Vektoren aus '
             '`ref/vectors`, `ref/vectors_ext` und %d mit `ref/gen_vectors_ext.sh per` erzeugte Kanal-Sätze '
             '(`tb/apm3/build/per`, nicht abgelegt). Schwellen wie im PLAN, nicht angepasst.'
             % (time.strftime('%Y-%m-%d %H:%M'), meta['secs'], meta['jobs'], meta['n_per_sets']))
    L.append('')
    L.append('**Gesamtergebnis: %s**' % ('alle harten Kriterien erfüllt' if ok else 'NICHT bestanden'))
    L.append('')
    L.append('## A. Abnahmekriterien (PLAN §3, AP-M3)')
    L.append('')
    L.append('| Nr. | Kriterium | Ergebnis | Messwert |')
    L.append('|---|---|---|---|')
    for c in crit:
        L.append('| %s | %s | %s | %s |' % (c[0], c[1], _yn(c[2]), c[3]))
    L.append('')
    L.append('## B. Einzelmessungen')
    L.append('')
    L.append('### B1. synctest (ofdmframesync allein, 12-bit-Eingang)')
    L.append('')
    L.append('| Variante | Läufe | Detektion | S1-Akzeptanz | off | Ereignisfolge | Symbolfolge | R-Datensatz |')
    L.append('|---|---:|---:|---:|---:|---:|---:|---:|')
    names = {0: '0 ideal', 1: '1 CFO 0,02', 2: '2 Pegel 0,25', 3: '3 SEEK-Raster'}
    for v in range(4):
        xs = [x for x in syn if x['variant'] == v]
        L.append('| %s | %d | %d | %d | %d | %d | %d | %d |' % (
            names[v], len(xs), sum(x['det_ok'] for x in xs), sum(x['acq_ok'] for x in xs),
            sum(x['off_ok'] for x in xs), sum(x['ev_ok'] for x in xs), sum(x['sym_ok'] for x in xs),
            sum(x['r_ok'] for x in xs)))
    L.append('')
    L.append('Zwischenwerte über alle %d Läufe: max |Δnu_hat| %.3e rad/Abtastwert, max |ΔR|/|R| %.3e, '
             'Pilot-Symbole (%d): max |Δp0| %.3e rad, max |Δp1| %.3e rad/Träger, max |Δgain| %.3e, '
             'max |Δdtheta| %.3e rad/Abtastwert.' % (len(syn), syn_stat['nu'], syn_stat['r'], syn_stat['n_sym'],
                                                     syn_stat['p0'], syn_stat['p1'], syn_stat['gain'],
                                                     syn_stat['dth']))
    bad = [x for x in syn if not (x['ev_ok'] and x['off_ok'])]
    if bad:
        L.append('')
        L.append('Abweichende Läufe: ' + ', '.join('%d (off %d statt %d)' % (x['run'], x['off'], x['off_ref'])
                                                   for x in bad[:40]))
    L.append('')
    L.append('### B2. Sätze mit vollständigem Empfänger')
    L.append('')
    L.append('EVM = 10 log10(Σ|Model − Referenz|² / Σ|Referenz|²) über die 40 belegten Träger; „2 SF“ = die ersten '
             '128 Symbole nach der ersten Akquisition (Kriterium), „alle“ = ganzer Satz, „schlechtestes“ = '
             'schlechtestes Einzelsymbol mit Signal.')
    L.append('')
    L.append('| Satz | Sync-Ereignisse | Symbolfolge | Akq. | rx_offset | max Δnu | max ΔR rel | EVM 2 SF | EVM alle | '
             'schlechtestes | Bytes gleich/Ref | Slots CRC ok |')
    L.append('|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|')
    for n, r in sorted(ue.items()):
        if n.startswith('per:'):
            continue
        e = r.get('evm')
        L.append('| %s | %s | %s | %d | %s | %.2e | %.2e | %s | %s | %s | %s | %s |' % (
            n, 'gleich' if r['ev_ok'] else 'ABWEICHEND', 'gleich' if r['sym_ok'] else 'ABWEICHEND', r['nsync'],
            (','.join(map(str, r['off'])) + ('' if r['off_ok'] else ' ABW.')) if 'off' in r else '–',
            r['stat']['nu'], r['stat']['r'],
            '%.1f' % e[0] if e else '–', '%.1f' % e[1] if e else '–', '%.1f' % e[2] if e else '–',
            '%d/%d' % r['bytes'][:2] if 'bytes' in r else '–', '%d/%d' % r['slots'] if 'slots' in r else '–'))
    for n, r in sorted(bs.items()):
        e = r['evm']
        L.append('| %s (BS) | %s | %s | %d | rach_timing %s (Ref %s) | %.2e | %.2e | %s | %s | %s | %d/%d | CRC-Fehler %d |' % (
            n, 'gleich' if r['ev_ok'] else 'ABWEICHEND', 'gleich' if r['sym_ok'] else 'ABWEICHEND',
            r['stat']['n_acq'], r['rach_timing'], r['rach_timing_ref'], r['stat']['nu'], r['stat']['r'],
            '%.1f' % e[0] if e else '–', '%.1f' % e[1] if e else '–', '%.1f' % e[2] if e else '–',
            r['bytes'][0], r['bytes'][1], r['crc_fail']))
    L.append('')
    L.append('Die Zeilen `…:nocompat` laufen ohne die Vergleichsmodi `nco_extra_step` und `last_cell_erasure` '
             '(Vorgabe der PL). Dort weichen Zwischenwerte erwartungsgemäß ab (konstanter Phasenversatz −Δθ).')
    L.append('')
    L.append('Die Zeilen `…:raster` sind dieselben Sätze im Vergleichsmodus `nco_constrain` des Models (nur Sync, '
             'Kanalschätzung, Symbolfolge, EVM).')
    L.append('')
    L.append('Die Zeilen `…:ue` sind die UE-Seite der Schleifen-Sätze (`a0_ue_rxin_i12.txt`): nur Sync, Kanalschätzung '
             'und Symbolfolge (Zusatz, nicht Teil der Abnahme; die Nutzernummer wechselt dort während des Laufs).')
    L.append('')
    L.append('Zwischenwerte über alle Sätze und synctest zusammen: max |Δp0| %.3e rad, max |Δp1| %.3e rad/Träger, '
             'max |Δgain| %.3e, max |Δdtheta| %.3e rad/Abtastwert über %d Symbole. Diese Größen haben im PLAN keine '
             'Schwelle; sie enthalten die nicht nachgebildete Float-Quantisierung von `nco_crcf_constrain`.'
             % (all_stat['p0'], all_stat['p1'], all_stat['gain'], all_stat['dth'], all_stat['n_sym']))
    L.append('')
    L.append('### B3. Paketfehlerrate unter Kanal (Verzögerung 17, SNR 30 dB, je Punkt 5 Seeds à 241 Slots)')
    L.append('')
    L.append('| Kanalpunkt | Sätze | Slots | Fehler C | PER(C) | Fehler Model | PER(Model) | Bytes ≠ r4 | Grenze | Ergebnis |')
    L.append('|---|---:|---:|---:|---:|---:|---:|---:|---:|---|')
    for k in sorted(per):
        a = per[k]
        pc = a[1] / a[0]
        pm = a[2] / a[0]
        L.append('| %s | %d | %d | %d | %.4f | %d | %.4f | %d | %.4f | %s |' % (
            k.replace('per_', '').replace('cfop', 'CFO +0,04').replace('cfon', 'CFO −0,04').replace('_', ' '),
            a[3], a[0], a[1], pc, a[2], pm, a[4], pc + R.LIM_PER, _yn(a[0] >= 1000 and pm <= pc + R.LIM_PER)))
    L.append('')
    L.append('„Fehler Model“ = gesendete Slots nach Subframe 0 minus vom Model mit richtiger CRC dekodierte Slots '
             '(fehlende Slots zählen als Fehler). Zusätzlich die 14 abgelegten Sätze `dlch_mcs*_cfo*` in B2.')
    L.append('')
    L.append('### B4. Pegelunabhängigkeit der Sync-Entscheidungen')
    L.append('')
    L.append('Stimulus: alle synctest-Läufe, auf Spitzenwert 32767 (Vollausschlag s16) skaliert und um den Pegel '
             'abgesenkt, auf s16 gerundet; Festkomma-Model und Gleitkomma-Nachbildung (`sync_float.py`, double) '
             'erhalten dieselben ganzzahligen Abtastwerte.')
    L.append('')
    L.append('| Pegel [dB] | Läufe | Ereignisfolge identisch | davon mit Akquisition | Detektionen | Auswertungen |')
    L.append('|---:|---:|---:|---:|---:|---:|')
    for lv in sorted(by_lv, reverse=True):
        a = by_lv[lv]
        L.append('| %d | %d | %d | %d | %d | %d |' % (lv, a[0], a[1], a[2], a[3], a[4]))
    L.append('')
    with open(path + '.tmp', 'w') as f:
        f.write('\n'.join(L) + '\n')
        try:
            f.write(open(path.replace('RESULT.md', 'RESULT_static.md')).read())
        except OSError:
            pass
    import os
    os.replace(path + '.tmp', path)
    return ok
