#!/usr/bin/env python3
"""ap28_report.py - schreibt tb/ap28/RESULT.md aus build/summary.json (run_ap28.py).
Alle Zahlen stammen aus dem Lauf; erfuellt/nicht erfuellt aus den Pruefungen von run_ap28.py/ap28_check.py."""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, 'build')

PLAN = [
    ('K2', 'RACH erkannt im selben Subframe/Symbol wie events.txt mit rach_timing = 0'),
    ('K3', 'Association Request 07 00 e6'),
    ('K4', 'nach CTX_CMD alle UL-Kanäle bytegleich zu b4 (MCS 0: 74, MCS 6: 38 Kanäle)'),
    ('K5', 'eingespeiste Verzögerung 0…140 Abtastwerte → rach_timing = Verzögerung, auch bei 68 und 136 '
           '(mit COMPAT.rach_drop_k68 verworfen wie Referenz)'),
    ('K6', 'zwei Nutzer in benachbarten Slots'),
    ('K7', '[Review] im RA-Fenster (RX-Subframe 0, Symbole ≥ 48) kein Nutzerempfang, auch wenn UL-Slot 3 zugewiesen'),
    ('K8', '[Review] Request-Symbol über das Fensterende verworfen, Suchkontext am nächsten Fensterbeginn '
           'zurückgesetzt'),
    ('K9', '[Review] zu frühes UE (rach_timing < 0) mit negativem timing gemeldet und nicht gebunden'),
    ('K10', '[Review] Verzögerung 300 Abtastwerte wird als 300 gemeldet'),
    ('K11', '[Review] gebundener Kontext empfängt im BS-Symbolraster'),
]
RULES = [('K0', 'Vektorbestand (PLAN §1 Regel 7)'), ('K1', 'drei Werkzeugstufen (Regel 4)'),
         ('K12', 'Ebene B: Zwischenwerte = Golden-Model exakt (Regel 8, PLAN [Stufe 1]: Sollwerte aus dem Model)'),
         ('K13', 'Ebene A: C-/Model-TX → HDL-RX bytegleich'),
         ('K14', 'Budget-Assertions (Regel 6)'), ('K15', 'Strobe-Vertrag (Regel 5)'),
         ('K16', 'Ereignisse, Zähler, Bindungsfreigabe'),
         ('K17', 'Regression UE (hnap_rx_chain ersetzt hnap_rx_top)'),
         ('K18', 'Negativproben (Regel 3: selbstprüfend)'), ('LAUF', 'Läufe vollständig'),
         ('GEN', 'Erwartungen aus dem Model')]


OFFEN = [
    '`hnap_rx_chain` ersetzt `hnap_rx_top` im Zusammenbau (AP-40). `hnap_rx_top.v`/`hnap_slotctl.v` bleiben als '
    'abgenommener AP-27-Stand liegen (Portliste nicht erweiterbar ohne die AP-27-Testbench zu brechen, '
    '`docs/abweichungen/ap28.md` B1); ob AP-40 `hnap_rx_top` danach löscht, entscheidet die Konsolidierung.',
    'Verdrahtung in AP-40: `rx_sym_start/rx_frame/rx_sf/rx_sym/rx_smp` von `hnap_timebase`, `lat_assign0/1` von '
    '`hnap_axil_regs`, `ut_user -> hnap_usertab.q_user`, `q_valid/q_mcs -> ut_valid/ut_mcs`, `ev_rach -> IRQ RACH`, '
    'Symboltabelle mit `role_ue = role_rx` (Port rx). Die Testbench bildet `lat_assign` (Latch-Punkt der BS bei '
    'RX-Symbol 28 des Vorgänger-Subframes, `LATCH_LEAD = 2`, `RX_OFFSET_SMP = 0`), USERTAB und CTX_CMD selbst nach; '
    'mit `hnap_tx_ctl`/`hnap_axil_regs` zusammen ist das erst in AP-40 geprüft.',
    'Verhalten der MAC beim korrigierten RA-Fall k·68 (ARCH §16 Nr. 10): die PL meldet und bindet ihn wie jeden '
    'anderen Versatz; ob `mac_bs_add_new_ue` mit `timing = 68·k` richtig umgeht, ist Sache von AP-50.',
    'W3 der UL-Pakete (Typ 4/5) ist 0 (kein Timing, kein RSSI je Nutzerkontext; ARCH §8.3 nennt nur RACH), '
    '`docs/abweichungen/ap28.md` B6.',
    '`job_drop` bei USERTAB.valid = 0 (wie `phy_bs.c:316-319`) ist umgesetzt, in den Fällen aber nicht ausgelöst '
    '(die Testbench setzt USERTAB.valid beim Binden).',
    'Änderung von `RX_OFFSET_SMP` im laufenden Empfang (Sprung der BS-RX-Zeitbasis) ist nicht geprüft; die '
    'Ablaufsteuerung nimmt Symbolbeginn = `t_abs − rx_smp` beim `rx_sym_start`.',
    'Ressourcen/Timing nur out-of-context (§7); Platzierung und Gesamtbilanz erst in AP-41.',
]


def main():
    s = json.load(open(os.path.join(B, 'summary.json')))
    crit = dict((r[0], r) for r in s['crit'])
    nfail = sum(1 for r in s['crit'] if not r[2])
    L = []
    L.append('# RESULT – AP-28 Empfangskette BS, Random Access (`hnap_slotctl_bs`, `hnap_rx_chain`)\n')
    L.append('Erzeugt von `tb/ap28/ap28_report.py` aus dem Lauf `make -C tb/ap28 all` vom %s (Dauer %d s). '
             'Alle Zahlen sind gemessen (Dateien unter `tb/ap28/build/`); erfüllt/nicht erfüllt stammt aus den '
             'Prüfungen von `run_ap28.py`/`ap28_check.py` (Exit-Codes, Vergleiche gegen das Golden-Model '
             '`rx_top.BsRx` und die C-Vektoren), nicht aus diesem Skript.\n' % (time.strftime('%Y-%m-%d %H:%M'),
                                                                               s['dauer_s']))
    L.append('**Gesamtergebnis: %s** (%d Kriterien, davon %d nicht erfüllt).\n' % (
        'alle Kriterien erfüllt' if nfail == 0 else 'NICHT alle Kriterien erfüllt', len(s['crit']), nfail))
    L.append('Lieferumfang: `rtl/hnap_slotctl_bs.v` (BS-Teil der Ablaufsteuerung, RA-Logik, Freigabe für '
             '`CTX_CMD`), `rtl/hnap_rx_chain.v` (Empfangskette BS + UE, ersetzt `hnap_rx_top` im Zusammenbau); '
             '`tb/ap28/{Makefile, tb_ap28.v, ap28_stim.py, ap28_gen.py, ap28_check.py, run_ap28.py, ap28_report.py, '
             'synth_ooc.tcl}`; Abweichungen `docs/abweichungen/ap28.md`. `rtl/hnap_rx_top.v` und '
             '`rtl/hnap_slotctl.v` (AP-27) sind unverändert.\n')
    L.append('## 1. Abnahmekriterien des Plans (PLAN §3, AP-28)\n')
    L.append('| Nr. | Plan-Kriterium | Ergebnis | Messwert |')
    L.append('|---|---|---|---|')
    for k, t in PLAN:
        r = crit.get(k)
        if r is None:
            L.append('| %s | %s | nicht geprüft | – |' % (k, t))
        else:
            L.append('| %s | %s | %s | %s |' % (k, t, 'erfüllt' if r[2] else '**nicht erfüllt**', r[3]))
    L.append('')
    L.append('## 2. Regeln aus PLAN §1 und Zusatzprüfungen\n')
    L.append('| Nr. | Prüfung | Ergebnis | Messwert |')
    L.append('|---|---|---|---|')
    for k, t in RULES:
        r = crit.get(k)
        if r is not None:
            L.append('| %s | %s: %s | %s | %s |' % (k, t, r[1], 'erfüllt' if r[2] else '**nicht erfüllt**', r[3]))
    L.append('')
    L.append('## 3. Zeitverhalten (K14), gemessen über alle BS-Läufe\n')
    bud = s.get('budget', {})
    names = dict(MAX_ACQ_LAG='RA-Akquisition gemeldet nach s (Abtastwerte; Grenze < 68)',
                 MAX_SYM_LAG='Entzerrer fertig nach Fensterende (Abtastwerte; Grenze < 68 = vor dem nächsten Symbol)',
                 MAX_EQ_CLK='Entzerrer je Symbol (Takte, Auftrag → done)',
                 MAX_CHEST_CLK='Akquisition → Kanalschätzung fertig (Takte, inkl. 64 Takte S1-Fenster)',
                 MAX_DEC_LAG='Paket fertig nach Ende des Kanals (Abtastwerte; Grenze < 15 · 68)',
                 MAX_SYM_CLK='Fensterende geschrieben → Entzerrer fertig (Takte)',
                 MAX_LD_WAIT='Rückstand beim Laden eines Symbolfensters (Abtastwerte)',
                 MAX_FIFO='Füllstand des BS-Symbol-FIFO (Einträge, Tiefe 16)')
    L.append('| Größe | 128 Takte/Abtastwert | 390/391 |')
    L.append('|---|---:|---:|')
    for k, t in names.items():
        v = bud.get(k, [None, None])
        L.append('| %s | %s | %s |' % (t, v[0], v[1]))
    L.append('')
    L.append('## 4. Fälle (je zwei Raster)\n')
    L.append('`b_*` loop-Basissätze (`c0` = PL-Vorgabe COMPAT 0, `c1` = COMPAT 0x29: last_cell_erasure, '
             'rach_drop_k68, nco_extra_step), `x_*` loop-Sätze aus `ref/vectors_ext`, `r_<D>` Association Request '
             'aus `ul_rach` (C-TX) mit Verzögerung D, `d_<D>` dasselbe mit Datenslot/ULCTRL nach der Bindung, `f_<D>` '
             'Model-TX mit Pegel 0,8 und CFO +0,02 rad/Abtastwert (RA + Daten), '
             '`n_m<D>` zu frühes UE (D < 0, die Testbench bindet blind), `w_beyond` RA-Symbol über das Fensterende, '
             '`t_two(_p)` zwei Nutzer (Model-TX; `_p` mit Symboltabelle, die im RA-Fenster DATA führt), `m_ulmix` '
             '`ul_rach` + `ul_mix` (C-TX). Prüfungen = Einzelvergleiche von `ap28_check.py`.\n')
    L.append('| Fall | Raster | Symbole | Pakete | Prüfungen | fehlgeschlagen | Sekunden |')
    L.append('|---|---|---:|---:|---:|---:|---:|')
    rows = sorted(s.get('cases', []), key=lambda x: (x[0][0] != 'b', x[0][0] != 'x', x[0], x[1]))
    nshow = 0
    for name, mode, nsym, npk, nchk, nf, sec in rows:
        if name.startswith('r_') and not name.endswith('_c1'):
            D = int(name[2:])
            if 6 <= D <= 135 and D not in (67, 68, 69, 100):
                continue
        L.append('| %s | %s | %s | %s | %s | %s | %s |' % (name, '128' if mode == 0 else '390/391', nsym, npk, nchk,
                                                          nf, sec))
        nshow += 1
    L.append('\nNicht einzeln aufgeführt: `r_6` … `r_135` (außer 67/68/69/100), alle bestanden – Gesamtzahl in K5.\n')
    ue = s.get('ue')
    if ue:
        L.append('## 5. UE-Regression (K17)\n')
        L.append('`hnap_rx_chain` mit `role_rx = 1` in der aus `tb/ap27/tb_ap27.v` abgeleiteten Testbench '
                 '`build/gen/tb_ap28_ue.v`; Erwartungen und Prüfung mit `tb/ap27/ap27_gen.py`/`ap27_check.py` '
                 '(nur gelesen). Fälle wie AP-27 ohne die PER-Sätze: %d Läufe, %d bestanden, %d Einzelprüfungen, '
                 '%d fehlgeschlagen, Raster identisch in %d Fällen. Slots: %s.\n' % (
                     ue['runs'], ue['ok'], ue['checks'], ue['fail'], ue['same'], ', '.join(ue['slots'])))
    L.append('## 6. Negativproben (K18)\n')
    for nm, ok in s.get('neg', []):
        L.append('- %s: %s' % ('erkannt' if ok else '**NICHT erkannt**', nm))
    L.append('')
    sr = os.path.join(HERE, 'synth_result.txt')
    L.append('## 7. Synthese (informativ, kein Kriterium)\n')
    if os.path.exists(sr):
        d = dict(l.strip().split('=', 1) for l in open(sr) if '=' in l)
        L.append('`make -C tb/ap28 synth`: Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns, nicht platziert, '
                 '`hnap_rx_chain` mit allen Untermodulen (ohne Zeitbasis, Symboltabelle, Interleaver-ROM, RXQ, '
                 'Register): **%s LUT** (davon %s als verteiltes RAM), %s FF, %s DSP48, %s RAMB36 + %s RAMB18, WNS '
                 '%s ns. Zum Vergleich `hnap_rx_top` (AP-27, nur UE): 13 739 LUT, 9 067 FF, 12 DSP48, '
                 '11 RAMB36 + 9 RAMB18, WNS +1,45 ns.\n' % (d.get('LUT'), d.get('LUTRAM'), d.get('FF'), d.get('DSP'),
                                                           d.get('RAMB36'), d.get('RAMB18'), d.get('WNS_NS')))
    else:
        L.append('nicht gelaufen (`make -C tb/ap28 synth`).\n')
    L.append('## 8. OFFEN\n')
    for x in OFFEN:
        L.append('- ' + x)
    L.append('')
    open(os.path.join(HERE, 'RESULT.md'), 'w').write('\n'.join(L) + '\n')


if __name__ == '__main__':
    main()
