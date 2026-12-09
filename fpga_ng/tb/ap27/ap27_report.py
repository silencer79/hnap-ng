#!/usr/bin/env python3
"""ap27_report.py - schreibt tb/ap27/RESULT.md aus build/summary.json und build/results.json (run_ap27.py).
Alle Zahlen stammen aus dem Lauf; erfuellt/nicht erfuellt aus den Pruefungen von run_ap27.py/ap27_check.py."""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, 'build')

PLAN = [
    ('K2', 'C-TX -> HDL-RX: alle Slots aller Saetze CRC-richtig und bytegleich (dl_mix 59/59, dl_mcs* je 4/4)'),
    ('K3', 'Sync wird beim Einspeisen von Subframe 0/Symbol 61 gemeldet'),
    ('K4', 'DLCTRL, Sync-Info (80 80 6c), Broadcast-Slot (Subframe 4, Slot 2, MCS 0) richtig'),
    ('K5', 'Zwischenwerte = Model exakt (f0...f3, m1...m5 mit denselben Schalterstellungen wie das RTL)'),
    ('K6', 'CFO +-0,04 rad/Abtastwert, SNR 30 dB: >= 1000 Slots je MCS, PER(HDL) = PER(Model), '
           'PER(Model) <= PER(C) + 0,005'),
    ('K7', 'keine Symbolverarbeitung und kein DLCTRL-Interrupt zwischen resync_arm und Akquisition'),
    ('K8', 'ausbleibende Praeambel -> SYNC_LOSS, Suche laeuft weiter'),
    ('K9', 'keine Budget-Assertion bei 128 Takten je Abtastwert'),
]
RULES = [('K0', 'Vektorbestand (PLAN §1 Regel 7)'), ('K1', 'drei Werkzeugstufen (Regel 4)'),
         ('K10', 'Strobe-Vertrag (Regel 5)'), ('K11', 'Epochenbefehl / Zeitbasis (N5)'),
         ('K12', 'Negativproben (Regel 3: selbstpruefend)'), ('LAUF', 'Laeufe vollstaendig'),
         ('GEN', 'Erwartungen aus dem Model')]


def main():
    s = json.load(open(os.path.join(B, 'summary.json')))
    res = json.load(open(os.path.join(B, 'results.json')))
    crit = dict((r[0], r) for r in s['crit'])
    nfail = sum(1 for r in s['crit'] if not r[2])
    L = []
    L.append('# RESULT – AP-27 Empfangskette UE (`hnap_rx_top`, `hnap_slotctl`)\n')
    L.append('Erzeugt von `tb/ap27/ap27_report.py` aus dem Lauf `make -C tb/ap27 all` vom %s (Dauer %d s). '
             'Alle Zahlen sind gemessen (Dateien unter `tb/ap27/build/`); erfüllt/nicht erfüllt stammt aus den '
             'Prüfungen von `run_ap27.py`/`ap27_check.py` (Exit-Codes, Vergleiche gegen das Golden-Model und die '
             'C-Vektoren), nicht aus diesem Skript.\n' % (time.strftime('%Y-%m-%d %H:%M'), s['dauer_s']))
    L.append('**Gesamtergebnis: %s** (%d Kriterien, davon %d nicht erfüllt).\n' % (
        'alle Kriterien erfüllt' if nfail == 0 else 'NICHT alle Kriterien erfüllt', len(s['crit']), nfail))
    L.append('Lieferumfang: `rtl/hnap_rx_top.v`, `rtl/hnap_slotctl.v` (UE-Teil); `tb/ap27/{Makefile, tb_ap27.v, '
             'ap27_gen.py, ap27_check.py, run_ap27.py, ap27_report.py, synth_ooc.tcl}`; Abweichungen '
             '`docs/abweichungen/ap27.md`.\n')
    L.append('## 1. Abnahmekriterien des Plans (PLAN §3, AP-27)\n')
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
    # PER
    L.append('## 3. Paketfehlerrate (K6)\n')
    L.append('Kanal-Sätze `ref/gen_vectors_ext.sh per build/per 5` (Verzögerung 17, CFO ±0,04 rad/Abtastwert, '
             'SNR 30 dB, 63 Subframes, 5 Seeds je Kanalpunkt). Fehler = Slot nach Subframe 0 nicht CRC-richtig oder '
             'Nutzbytes ≠ `s1_fecin_bytes` (oder nicht dekodiert). C = `r5_result.txt` des Harness.\n')
    L.append('| Kanalpunkt | Sätze | Slots | Fehler HDL | Fehler Model | Fehler C | PER(HDL) | PER(Model) | PER(C) |')
    L.append('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for k in sorted(s.get('per', {})):
        p = s['per'][k]
        n = p['sent']
        L.append('| MCS %s, CFO %s | %d | %d | %d | %d | %d | %.4f | %.4f | %.4f |' % (
            k[:-1], '+0,04' if k[-1] == 'p' else '−0,04', p['sets'], n, p['err_hdl'], p['err_model'], p['err_c'],
            p['err_hdl'] / n, p['err_model'] / n, p['err_c'] / n))
    L.append('')
    # Budget
    L.append('## 4. Zeitverhalten (K9), gemessen über alle Läufe\n')
    bud = s.get('budget', {})
    names = dict(MAX_ACQ_LAG='Akquisition gemeldet nach s (Abtastwerte; Grenze < 68)',
                 MAX_SYM_LAG='Entzerrer fertig nach Fensterende (Abtastwerte; Grenze < 68 = vor dem nächsten Symbol)',
                 MAX_EQ_CLK='Entzerrer je Symbol (Takte, Auftrag -> done)',
                 MAX_CHEST_CLK='acq -> Kanalschätzung fertig (Takte, inkl. 64 Takte S1-Fenster)',
                 MAX_DEC_LAG='Paket fertig nach Ende des Kanals (Abtastwerte; Grenze < 15 · 68)',
                 MAX_SYM_CLK='Fensterende geschrieben -> Entzerrer fertig (Takte)',
                 MAX_LD_WAIT='Rückstand beim Laden eines Symbolfensters (Abtastwerte)')
    L.append('| Größe | 128 Takte/Abtastwert | 390/391 |')
    L.append('|---|---:|---:|')
    for k, nm in names.items():
        v = bud.get(k, [None, None])
        L.append('| %s | %s | %s |' % (nm, v[0], v[1]))
    L.append('')
    # Faelle
    L.append('## 5. Fälle (je zwei Raster)\n')
    L.append('`b_*` Basissätze `ref/vectors` (c0 = PL-Vorgabe COMPAT 0, c1 = COMPAT.last_cell_erasure + '
             'nco_extra_step), `l_dl_mix` SYNC_LOSS-Satz, `x_*` Kanal-Sätze `ref/vectors_ext/dlch_*`, `p_*` PER-Sätze. '
             'Prüfungen = Einzelvergleiche von `ap27_check.py` (Ebene B + Ebene A + Budget), Zeit = Simulationsdauer.\n')
    L.append('| Fall | Raster | Prüfungen | fehlgeschlagen | Symbole | Pakete | Akquisitionen | Slots ok/gesendet | Sekunden |')
    L.append('|---|---|---:|---:|---:|---:|---:|---|---:|')
    for r in sorted(res, key=lambda r: (r['name'], r['mode'])):
        if r['name'].startswith('p_') and r['mode'] == 1:
            continue
        rr = r['res'] or dict(cnt={}, fail={}, val={})
        v = rr['val']
        nf = sum(x for k, x in rr['fail'].items() if not k.startswith('i_'))
        so = '%s/%s' % (v.get('slots_ok'), v.get('slots_sent')) if v.get('slots_sent') is not None else '–'
        L.append('| %s | %s | %d | %d | %s | %s | %s | %s | %.0f |' % (
            r['name'], '128' if r['mode'] == 0 else '390/391', sum(rr['cnt'].values()), nf, v.get('SYMBOLS'),
            v.get('PACKETS'), v.get('n_acq'), so, r['sec']))
    np_ = len([r for r in res if r['name'].startswith('p_')])
    L.append('\nPER-Sätze: %d Läufe (je Satz beide Raster; in der Tabelle nur 128 aufgeführt, Raster-Gleichheit in K10).\n'
             % np_)
    # Negativproben
    L.append('## 6. Negativproben (K12)\n')
    for t, ok in s.get('neg', []):
        L.append('- %s: %s' % ('erkannt' if ok else '**nicht erkannt**', t))
    L.append('')
    sy = os.path.join(HERE, 'synth_result.txt')
    if os.path.exists(sy):
        d = dict(l.strip().split('=', 1) for l in open(sy) if '=' in l)
        L.append('## 7. Synthese (informativ, kein Kriterium)\n')
        L.append('`make -C tb/ap27 synth`: Vivado 2022.2, xc7z020clg400-1, out-of-context, 10 ns, nicht platziert, '
                 '`hnap_rx_top` mit allen Untermodulen (ohne Zeitbasis, Symboltabelle, Interleaver-ROM, RXQ, '
                 'Register): **%s LUT** (davon %s als verteiltes RAM), %s FF, %s DSP48, %s RAMB36 + %s RAMB18, '
                 'WNS %s ns. ARCH §7 schätzt für dieselben Gruppen (Ringpuffer/Lader/NCO/Sync, CORDIC/Dividierer/'
                 'Kanalschätzung, Entzerrer/Kontexte/Zellen-FIFO, Demapper/Softbuf, Viterbi, Descrambler/CRC) zusammen '
                 '≈ 7 300 LUT / 7 600 FF / 15 DSP / 12 RAMB36 (ohne die RX-FFT); die LUT liegen fast doppelt so hoch (die Einzelpakete '
                 'AP-24…26 meldeten das schon je Modul).\n' % (d.get('LUT'), d.get('LUTRAM'), d.get('FF'), d.get('DSP'),
                                                             d.get('RAMB36'), d.get('RAMB18'), d.get('WNS_NS')))
    L.append('## 8. OFFEN\n')
    for o in OFFEN:
        L.append('- ' + o)
    L.append('')
    open(os.path.join(HERE, 'RESULT.md'), 'w').write('\n'.join(L) + '\n')


OFFEN = [
    'BS-Teil von `hnap_slotctl` (RA-Fenster, gebundene Kontexte, UL-Slots, Soft-/PN-Reset) gehört zu AP-28; '
    '`hnap_rx_top` hat nur den UE-Ablauf.',
    'Schreib-Arbiter der RXQ (weitere Erzeuger TRACE, Sync-Ereignis-Paket type 7) und die Verdrahtung der Register, '
    'Zähler und Interrupts (`hnap_axil_regs`) sind Sache von AP-40; die Signale liegen als Ports an.',
    'UE_ID.mcs_dl ist ein einziges Register; die Referenz-Sätze ändern die MCS je Slot. Die Testbench legt die MCS '
    'je Slot aus `dl_assign.txt` an (wie die Software es je DLCTRL tun müsste). Wie die PS das zeitgerecht schreibt '
    '(Abtastzeitpunkt = Auftrag beim ersten Symbol des Slots), ist für AP-50 offen (docs/abweichungen/ap27.md A6).',
    'SYNC_LOSS-Frist (n47 + 1088, Meldung spätestens bei n47 + 1156) ist eine Festlegung dieses Pakets; die Referenz '
    'kennt keinen Sync-Verlust (A5).',
    'Ressourcen/Timing des Verbunds nur out-of-context synthetisiert (§7); Platzierung und Gesamtbilanz erst in AP-41.',
    'Iverilog-Simulation des Verbunds wurde nicht gefahren (nur Lint); simuliert wird mit Verilator (ARCH §6).',
]

if __name__ == '__main__':
    main()
