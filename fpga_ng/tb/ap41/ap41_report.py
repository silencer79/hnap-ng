#!/usr/bin/env python3
"""ap41_report.py - schreibt tb/ap41/RESULT.md aus build/summary.json, build/check.json und den Vivado-Berichten.

Alle Zahlen stammen aus dem letzten Lauf von run_ap41.py; erfuellt/nicht erfuellt kommt aus den Pruefungen von
run_ap41.py/ap41_check.py, nicht aus diesem Skript.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FPGA = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(HERE, 'build')
OUT = os.path.join(BUILD, 'out')
REP = os.path.join(OUT, 'reports')
sys.path.insert(0, HERE)
import ap41_check as C  # noqa: E402

# ARCH §7 Schaetztabelle: (Gruppe, LUT, FF, DSP, RAMB36) und die gemessenen Instanzen (Pfad unter hnap_system_i)
UT = 'hnap_top_0/inst/u_top'
GROUPS = [
    ('axi_ad9361 (LVDS, 2R2T)', (2869, 6107, 20, 0), ['axi_ad9361_0']),
    ('PS7, Reset, AXI-Interconnect 1->2', (550, 700, 0, 0), ['sys_ps7', 'sys_rstgen', 'axi_ic_ctrl']),
    ('hnap_afifo x2, hnap_rate_rx/tx (+ l_clk-Logik/Messregister von hnap_top)', (800, 1100, 4, 1),
     [UT + '/(u_top)', UT + '/u_afifo_rx', UT + '/u_afifo_tx', UT + '/u_rate_rx', UT + '/u_rate_tx']),
    ('hnap_axil_regs, hnap_irq, TXMEM, USERTAB, hnap_rxq', (1500, 2000, 0, 5),
     [UT + '/u_core/u_regs', UT + '/u_core/u_rxq']),
    ('hnap_timebase, hnap_symtab (x2), hnap_ptt, hnap_tx_ctl, hnap_slotctl (UE + BS)', (1500, 1600, 0, 1),
     [UT + '/u_core/u_tb', UT + '/u_core/u_strx', UT + '/u_core/u_tx/u_symtab', UT + '/u_core/u_tx/u_ptt',
      UT + '/u_core/u_tx/u_ctl', UT + '/u_core/u_rx/u_sc', UT + '/u_core/u_rx/u_sb']),
    ('TX: Coder, Mapper, hnap_ofdm_tx, ROMs + TX-FFT (halbe Gruppe "hnap_fft64 x2")', (1100 + 450, 1200 + 600, 3, 2.5),
     [UT + '/u_core/u_tx/u_coder', UT + '/u_core/u_tx/u_mapper', UT + '/u_core/u_tx/u_ofdm']),
    ('hnap_ilv_rom', (50, 50, 0, 6), [UT + '/u_core/u_ilv']),
    ('RX-FFT (halbe Gruppe "hnap_fft64 x2")', (450, 600, 3, 0.5), [UT + '/u_core/u_rx/u_fft']),
    ('hnap_rx_ringbuf, hnap_rx_load, hnap_nco, hnap_sync', (1800, 2000, 5, 1),
     [UT + '/u_core/u_rx/u_rb', UT + '/u_core/u_rx/u_ld', UT + '/u_core/u_rx/u_sync']),
    ('hnap_cordic, hnap_divu, hnap_chest', (1300, 1400, 2, 1),
     [UT + '/u_core/u_rx/u_cor', UT + '/u_core/u_rx/u_div', UT + '/u_core/u_rx/u_chest']),
    ('hnap_eq_track, hnap_ctx_ram (hnap_cellfifo steckt im Backend)', (1500, 1800, 5, 2),
     [UT + '/u_core/u_rx/u_eq', UT + '/u_core/u_rx/u_ctx']),
    ('Backend: hnap_demap_soft, hnap_softbuf, hnap_viterbi27, hnap_descr_crc, CRC, m-Seq. (hnap_rx_backend)',
     (1000 + 1300 + 400, 1000 + 1000 + 400, 3, 8), [UT + '/u_core/u_rx/u_be']),
    ('Debug: Ringe, hnap_loop, TRACE, FEC-Job (hnap_dbg)', (900, 1000, 2, 18), [UT + '/u_core/u_dbg']),
]
ARCH_SUM = (17500, 22600, 47, 46)


def rd(p):
    with open(p, errors='replace') as f:
        return f.read()


def hier_paths(rows):
    """Vollstaendige Pfade aus der Einrueckung der hierarchischen Tabelle."""
    stack = []
    out = {}
    for r in rows:
        d = r['depth']
        stack = stack[:d]
        stack.append(r['inst'])
        out['/'.join(stack)] = r
    return out


def fmt(x):
    if isinstance(x, float) and x != int(x):
        return ('%.1f' % x).replace('.', ',')
    return '{:,}'.format(int(x)).replace(',', ' ')


def timing18_stifte(path):
    """TIMING-18 aus report_methodology dieses Baus: '× N laut `methodology.rpt`: LVDS-Stifte …; dazu …' (Busse
    zusammengefasst). Nachschaerfung AP-42: vorher stand hier fest `gpio_ctl`, das der Neubau nicht mehr meldet."""
    if not os.path.exists(path):
        return '(kein `methodology.rpt`) Stifte'
    bits = re.findall(r'^TIMING-18#\d+ .*\n.*\nAn? (?:input|output) delay is missing on (\S+) relative to', rd(path),
                      re.M)
    bus = {}
    for b in bits:
        m = re.match(r'^(.*?)(?:\[(\d+)\])?$', b)
        bus.setdefault(m.group(1), set()).update([int(m.group(2))] if m.group(2) else [])

    def nm(n):
        i = sorted(bus[n])
        if not i:
            return '`%s`' % n
        if i == list(range(i[0], i[-1] + 1)):
            return '`%s[%d:%d]`' % (n, i[-1], i[0]) if len(i) > 1 else '`%s[%d]`' % (n, i[0])
        return '`%s[%s]`' % (n, ','.join(str(x) for x in i))
    lvds = sorted(n for n in bus if re.match(r'^(rx|tx)_\w+_[pn]$', n))
    rest = sorted(n for n in bus if n not in lvds)
    return '× %d laut `methodology.rpt`: LVDS-Stifte %s%s' % (
        len(bits), ', '.join(nm(n) for n in lvds) or 'keine', ('; dazu ' + ', '.join(nm(n) for n in rest)) if rest
        else '')


def zeitreserve(path):
    """OFFEN 6 aus summary.txt dieses Baus (Nachschaerfung AP-42: vorher feste Zahlen des Baus vor AP-42)."""
    s = {}
    if os.path.exists(path):
        for l in rd(path).splitlines():
            if '=' in l:
                k, v = l.split('=', 1)
                s[k.strip()] = v.strip()

    def ns(k):
        try:
            return ('%+.3f ns' % float(s[k])).replace('.', ',')
        except (KeyError, ValueError):
            return '? ns'
    return 'WNS `clk_fpga_0` %s, `rx_clk` %s, WHS %s' % (ns('wns_clk_fpga_0'), ns('wns_rx_clk'), ns('whs'))


def main():
    s = json.load(open(os.path.join(BUILD, 'summary.json')))
    chk = json.load(open(os.path.join(BUILD, 'check.json'))) if os.path.exists(os.path.join(BUILD, 'check.json')) \
        else {'data': {}}
    meta, items = s['meta'], s['items']
    data = chk['data']
    nf = sum(1 for i in items if i['hart'] and not i['ok'])
    L = []
    w = L.append
    w('# AP-41 – Board-Build (ohne Gerät) – Protokoll')
    w('')
    viv = meta['vivado']
    # Make-Ziel des Laufs (tb/ap41/Makefile): nodbg = --reuse --nodbg, recheck = --reuse, all = frischer Bau
    # (Nachschaerfung AP-42: vorher stand bei --reuse ohne --nodbg "all" bzw. "nodbg" im Kopf)
    lauf = 'nodbg' if meta.get('nodbg') else ('recheck' if meta.get('reuse') else 'all')
    if isinstance(viv, dict):
        vtxt = 'Vivado-Lauf: %d s, Exit %d%s' % (viv['sekunden'], viv['rc'], (
            ', frisch gebaut im Lauf vom %s; die Prüfung wurde danach mit `make -C tb/ap41 %s` auf diesem Bau '
            'wiederholt' % (viv.get('start', '?'), lauf)) if viv.get('wiederverwendet') else ', frisches Projekt')
        if meta.get('ng_stand'):                    # NG: Lint gegen den gebauten Stand der ng/rtl-Module
            vtxt += '; Lint mit NG_STAND=%s (Kopie der gebauten ng/rtl-Module, vor ng/rtl gesucht)' % meta['ng_stand']
        if isinstance(viv.get('teile'), dict):      # NG: Bau in Abschnitten (run_ap41.py --teil synth/impl/bit)
            vtxt += ', gebaut in Abschnitten ab %s: %s' % (viv.get('start', '?'), ', '.join(
                '%s %d s Exit %d' % (k, v['sekunden'], v['rc']) for k, v in viv['teile'].items()))
    else:
        vtxt = 'Vivado-Lauf: %s' % viv
    w('Erzeugt von `tb/ap41/ap41_report.py` aus dem Lauf `make -C tb/ap41 %s` vom %s, Laufzeit %d s (%s). Alle '
      'Zahlen sind gemessen (Berichte `tb/ap41/build/out/reports/`, Vivado-Mitschrift `tb/ap41/build/vivado_dbg1.log`, '
      'Zusammenfassung `tb/ap41/build/summary.json`); erfüllt/nicht erfüllt stammt aus `run_ap41.py`/'
      '`ap41_check.py`, nicht aus diesem Skript.' % (lauf, meta['start'],
                                                     meta['sekunden'], vtxt))
    w('')
    w('**Gesamtergebnis: %s** (%d harte Einzelprüfungen, davon %d nicht erfüllt).' % (
        'alle Kriterien erfüllt' if nf == 0 else 'NICHT alle Kriterien erfüllt',
        sum(1 for i in items if i['hart']), nf))
    w('')
    w('Lieferumfang: `board/hnap_board_top.v` (Stiftebene), `board/hnap_top_bd.v` (Hülle von `hnap_top` mit '
      'Schnittstellen-Marken für die Modulreferenz), `board/constraints/libresdr_hnap.xdc`, '
      '`board/scripts/create_bd.tcl`, `board/scripts/build_hw.tcl`; Testbench `tb/ap41/{Makefile, run_ap41.py, '
      'ap41_check.py, ap41_report.py, tb_ap41_board.v, stub/hnap_system_wrapper.v}`; Abweichungen '
      '`docs/abweichungen/ap41.md`. Von AP-42 (`scratch/korrektur/KORREKTURPLAN.md` „## AP-42“) geändert: alle '
      'fünf Board-Dateien und `tb/ap41/{tb_ap41_board.v, run_ap41.py, ap41_report.py}` (Zeilen und Gründe: '
      '`docs/abweichungen/ap42.md`).')
    w('')
    # ---------------------------------------------------------------- Kriterien
    w('## 1. Kriterien')
    w('')
    groups = [
        ('K1', 'PLAN AP-41', 'Vivado 2022.2 im Batch: Bitstrom ohne negativen Slack (Setup und Hold)'),
        ('K2', 'PLAN AP-41', '`report_cdc` ohne kritische Meldung (mit ARCH §4.4: kein pauschales '
                             '`set_clock_groups`, Ausnahmen nur benannt)'),
        ('K3', 'PLAN AP-41', '`report_utilization` hierarchisch im Protokoll; Abgleich mit ARCH §7 – bei > 60 % LUT '
                             'Befund'),
        ('K4', 'PLAN AP-41', 'Nichts unter `/home/kevin/openwifi` geschrieben (Zeitstempelprobe vor/nach)'),
        ('D', 'PLAN AP-41 Dateien/[Stufe 1]', 'Bauinhalt gegen die Quellen: PS7-Werte aus `system.bd:407-1331`, '
                                              '`axi_ad9361`-Parameter, Adressen, Netze, ROM-Dateien als Quellen, '
                                              'Part als Variable'),
        ('L', 'Regel 4', 'drei Werkzeugstufen für die neuen Verilog-Dateien'),
        ('B', 'Regel 3', 'Stiftebene `hnap_board_top` gegen die Belegung des openwifi-Tops, RTL-Mutanten erkannt'),
        ('G', 'Regel 3', 'Gegenproben: verfälschte Berichte lassen die jeweilige Prüfung scheitern'),
        ('K0', 'Regel 1', 'HNAP-Quellbaum unverändert'),
    ]
    w('| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen (gemessen) |')
    w('|---|---|---|---|---|')
    for g, src, crit in groups:
        gi = [i for i in items if i['grp'] == g]
        if not gi:
            continue
        ok = all(i['ok'] for i in gi if i['hart'])
        cells = '<br>'.join('%s **%s**: %s' % ('✔' if i['ok'] else '✘', i['id'],
                                                str(i['gemessen']).replace('|', '\\|')[:600]) for i in gi)
        w('| %s | %s | %s | %s | %s |' % (g, src, crit, 'erfüllt' if ok else '**nicht erfüllt**', cells))
    ni = [i for i in items if i['grp'] == 'N']
    if ni:
        w('| N | informativ | Lauf mit `HNAP_DBG = 0` | %s | %s |' % (
            'bestanden' if all(i['ok'] for i in ni) else 'nicht bestanden',
            '<br>'.join('%s: %s' % (i['id'], i['gemessen']) for i in ni)))
    w('')
    # ---------------------------------------------------------------- Timing
    w('## 2. Zeitverhalten nach dem Routen')
    w('')
    if os.path.exists(os.path.join(REP, 'impl_timing.rpt')):
        t = rd(os.path.join(REP, 'impl_timing.rpt'))
        ts = C.parse_timing_summary(os.path.join(REP, 'impl_timing.rpt'))
        if ts:
            w('Gesamt: WNS %.3f ns (TNS %.3f, %d von %d Endpunkten verletzt), WHS %.3f ns (THS %.3f, %d von %d), '
              'WPWS %.3f ns. %s' % (ts['WNS'], ts['TNS'], ts['TNS_fail'], ts['TNS_total'], ts['WHS'], ts['THS'],
                                    ts['THS_fail'], ts['THS_total'], ts['WPWS'],
                                    'Vivado: „All user specified timing constraints are met.“' if ts['met'] else
                                    'Vivado meldet verletzte Vorgaben.'))
            w('')
        for title in ('Clock Summary', 'Intra Clock Table', 'Inter Clock Table', 'Other Path Groups Table'):
            m = re.search(r'\|\s*' + re.escape(title) + r'\s*\n\|\s*-+\s*\n-+\n\n(.*?)\n\n\n', t, re.S)
            if m:
                w('%s:' % title)
                w('')
                w('```')
                w(m.group(1).rstrip())
                w('```')
                w('')
        w('Takte: `rx_clk` = `create_clock` 6,250 ns (160 MHz; NG ab Stand M2, Bestand 4 ns, Bau M1 16,276 ns, Begründung in `board/constraints/libresdr_hnap.xdc`) auf `rx_clk_in_p` (= `l_clk` der IP), `clk_fpga_0` = FCLK0 10 ns, '
          '`clk_fpga_1` = FCLK1 5 ns (IDELAYCTRL). Implementierung: `opt_design`, `place_design -directive Explore`, '
          '`phys_opt_design -directive AggressiveExplore`, `route_design -directive Explore` (bei WNS < 0 nach dem '
          'Routen zusätzlich `phys_opt_design`); NG: in den Abschnitten synth, place, impl, bit gebaut.')
        w('')
    # ---------------------------------------------------------------- CDC
    w('## 3. CDC (`report_cdc`)')
    w('')
    if os.path.exists(os.path.join(REP, 'cdc.rpt')):
        t = rd(os.path.join(REP, 'cdc.rpt'))
        m = re.search(r'(Severity\s+Source Clock.*?)\n\n', t, re.S)
        if m:
            w('```')
            w(m.group(1).rstrip())
            w('```')
            w('')
        rules, drows = C.parse_cdc_details(os.path.join(REP, 'cdc_details.rpt'))
        w('Regeln (`report_cdc -details`): ' + ', '.join('%s (%s) × %d' % (k[1], k[0], v) for k, v in
                                                         sorted(rules.items(), key=lambda x: int(x[0][1][4:]))) + '.')
        w('')
        exc = {}
        for r in drows:
            exc[r['exc']] = exc.get(r['exc'], 0) + 1
        w('Ausnahmen je Endpunkt (alle %d Endpunkte von `report_cdc -details`): %s – jeder Endpunkt trägt eine '
          'Ausnahme (Prüfung `k2_cdc_jeder_uebergang_benannt`); die Spalte „Exceptions“ der Zusammenfassung nennt '
          'nur eine Ausnahme je Taktpaar. Kein `set_clock_groups`: alle übrigen Pfade zwischen den Takten würden '
          'synchron geprüft (so im ersten Entwicklungslauf bei vier Gray-MSB-Pfaden, `docs/abweichungen/ap41.md` §6).'
          % (len(drows), ', '.join('%s %d' % kv for kv in sorted(exc.items()))))
        w('')
        ours = [r for r in drows if '/u_top/' in r['to']]
        agg = {}
        for r in ours:
            f = re.sub(r'.*/u_top/', '', r['from'])
            to = re.sub(r'.*/u_top/', '', r['to'])
            f = re.sub(r'\[\d+(:\d+)?\]', '[]', f)
            f = re.sub(r'mem_reg_0_15_\d+_\d+/RAM\w+', 'mem_reg (RAMD32)', f)
            to = re.sub(r'\[\d+(:\d+)?\]', '[]', to)
            key = (r['src_clk'], r['dst_clk'], r['id'], r['sev'], r['exc'], f, to)
            agg[key] = agg.get(key, 0) + 1
        w('Übergänge in `hnap_top` (ARCH §4.4, Ausnahmen aus `libresdr_hnap.xdc`):')
        w('')
        w('| von | nach | Regel | Ausnahme | Quelle | Ziel | Zeilen |')
        w('|---|---|---|---|---|---|---:|')
        for k, v in sorted(agg.items()):
            w('| %s | %s | %s %s | %s | `%s` | `%s` | %d |' % (k[0], k[1], k[2], k[3], k[4], k[5], k[6], v))
        w('')
        w('Die übrigen Endpunkte liegen in `axi_ad9361_0` (up_xfer_cntrl/up_xfer_status/up_clock_mon/ad_rst/'
          'up_delay_cntrl) und tragen die `set_false_path`-Ausnahmen der ADI-IP selbst.')
        w('')
    if os.path.exists(os.path.join(REP, 'cdc_constraint_hits.txt')):
        w('Treffer der benannten Ausnahmen (`build/out/reports/cdc_constraint_hits.txt`, nur sequentielle Zellen):')
        w('')
        w('```')
        w(rd(os.path.join(REP, 'cdc_constraint_hits.txt')).rstrip())
        w('```')
        w('')
    # ---------------------------------------------------------------- Auslastung
    w('## 4. Auslastung (nach dem Routen)')
    w('')
    if os.path.exists(os.path.join(REP, 'impl_utilization.rpt')):
        flat = C.parse_util_flat(os.path.join(REP, 'impl_utilization.rpt'))
        w('| Betriebsmittel | belegt | vorhanden | Anteil |')
        w('|---|---:|---:|---:|')
        for k in ('Slice LUTs', 'LUT as Logic', 'LUT as Memory', 'Slice Registers', 'Block RAM Tile', 'RAMB36/FIFO',
                  'RAMB18', 'DSPs', 'Bonded IOB', 'BUFGCTRL'):
            if k in flat:
                v = flat[k]
                w('| %s | %s | %s | %s %% |' % (k, fmt(v['used']), fmt(v['avail']),
                                               ('%.2f' % v['pct']).replace('.', ',')))
        w('')
        lut = flat.get('Slice LUTs', {}).get('pct', 0)
        w('**Abgleich mit ARCH §7:** %s' % (
            'LUT-Anteil %.2f %% < 60 %% – kein Befund nach ARCH §7 („Schwelle für Umbau: > 60 %% LUT im ersten '
            'vollständigen Synthesebericht“).' % lut if lut <= 60 else
            '**BEFUND: LUT-Anteil %.2f %% > 60 %%** (ARCH §7 Schwelle für Umbau).' % lut))
        w('')
    if os.path.exists(os.path.join(REP, 'impl_utilization_hier.rpt')):
        hdr, rows = C.parse_util_hier(os.path.join(REP, 'impl_utilization_hier.rpt'))
        paths = hier_paths(rows)
        base = 'hnap_board_top/i_system_wrapper/hnap_system_i/'

        def get(p):
            return paths.get(base + p)
        w('Gruppen der Schätztabelle ARCH §7 gegen die gemessenen Instanzen (LUT = „Total LUTs“, Block-RAM in '
          'RAMB36-Kacheln = RAMB36 + RAMB18/2; Schätzung / gemessen):')
        w('')
        w('| Gruppe ARCH §7 | Instanzen | LUT | FF | DSP | Block-RAM |')
        w('|---|---|---:|---:|---:|---:|')
        tot = [0, 0, 0, 0.0]
        for name, est, insts in GROUPS:
            m = [0, 0, 0, 0.0]
            miss = []
            for p in insts:
                r = get(p)
                if r is None:
                    miss.append(p)
                    continue
                m[0] += r['Total LUTs']
                m[1] += r['FFs']
                m[2] += r['DSP Blocks']
                m[3] += r['RAMB36'] + r['RAMB18'] / 2.0
            for k in range(4):
                tot[k] += m[k]
            w('| %s | %s%s | %s / **%s** | %s / **%s** | %s / **%s** | %s / **%s** |' % (
                name, ', '.join('`%s`' % p.replace(UT + '/', '').replace('u_core/', '') for p in insts),
                (' (fehlt: %s)' % miss) if miss else '', fmt(est[0]), fmt(m[0]), fmt(est[1]), fmt(m[1]),
                fmt(est[2]), fmt(m[2]), fmt(est[3]), fmt(m[3])))
        top = rows[0] if rows else None
        if top:
            rest = [top['Total LUTs'] - tot[0], top['FFs'] - tot[1], top['DSP Blocks'] - tot[2],
                    top['RAMB36'] + top['RAMB18'] / 2.0 - tot[3]]
            w('| Differenz Summe − Gruppen (Hüllen, eigene Logik von `hnap_core`/`hnap_rx_chain`/`hnap_tx_top`, '
              'hierarchieübergreifend zusammengelegte LUTs) | – | – / **%s** | '
              '– / **%s** | – / **%s** | – / **%s** |' % tuple(fmt(x) for x in rest))
            w('| **Summe** | `hnap_board_top` | %s / **%s** | %s / **%s** | %s / **%s** | %s / **%s** |' % (
                fmt(ARCH_SUM[0]), fmt(top['Total LUTs']), fmt(ARCH_SUM[1]), fmt(top['FFs']), fmt(ARCH_SUM[2]),
                fmt(top['DSP Blocks']), fmt(ARCH_SUM[3]), fmt(top['RAMB36'] + top['RAMB18'] / 2.0)))
        w('')
        w('Hierarchische Auslastung (`report_utilization -hierarchical`, Auszug bis `hnap_top`-Ebene 3 und die '
          'übrigen Zellen des Block-Designs bis Ebene 5; vollständig in `build/out/reports/impl_utilization_hier.rpt`):')
        w('')
        cols = ['Total LUTs', 'Logic LUTs', 'LUTRAMs', 'SRLs', 'FFs', 'RAMB36', 'RAMB18', 'DSP Blocks']
        w('| Instanz | Modul | ' + ' | '.join(cols) + ' |')
        w('|---|---|' + '---:|' * len(cols))
        for p, r in paths.items():
            rel = p[len(base):] if p.startswith(base) else None
            depth = r['depth']
            show = False
            if rel is None:
                show = depth <= 3
            elif rel.startswith(UT):
                show = rel.count('/') <= 5
            else:
                show = depth <= 5
            if show:
                w('| %s%s | %s | %s |' % ('&nbsp;' * 2 * depth, r['inst'], r['module'],
                                         ' | '.join(str(r[c]) for c in cols)))
        w('')
    # ---------------------------------------------------------------- ohne Debug (informativ)
    cn = os.path.join(BUILD, 'check_nodbg.json')
    if os.path.exists(cn):
        d0 = json.load(open(cn))
        sm, fl = d0['data'].get('summary', {}), d0['data'].get('util_flat', {})
        ok0 = sum(1 for i in d0['items'] if i['ok'])
        w('### Ohne Debug-Infrastruktur (`HNAP_DBG = 0`, informativ, `make -C tb/ap41 nodbg`)')
        w('')
        w('Eigener Vivado-Lauf nach `build/out_nodbg/` mit denselben Prüfungen (%d von %d bestanden): WNS %s ns, '
          'WHS %s ns, Ergebnis `%s`; %s Slice-LUT (%s %%), %s FF, %s DSP, %s RAMB36 + %s RAMB18 (ARCH §7 „ohne Debug“: '
          '31 %% LUT, 28 RAMB36). Damit ist der Nachweis „Gesamtentwurf ohne Debug-Module baut“ aus ap32 OFFEN 5 '
          'erbracht (Funktion bei `HNAP_DBG = 0`: AP-40 Lauf `kd_nodbg_sys`).' % (
              ok0, len(d0['items']), sm.get('wns'), sm.get('whs'), sm.get('result'),
              fmt(fl.get('Slice LUTs', {}).get('used', 0)),
              ('%.2f' % fl.get('Slice LUTs', {}).get('pct', 0)).replace('.', ','),
              fmt(fl.get('Slice Registers', {}).get('used', 0)), fmt(fl.get('DSPs', {}).get('used', 0)),
              fmt(fl.get('RAMB36/FIFO', {}).get('used', 0)), fmt(fl.get('RAMB18', {}).get('used', 0))))
        w('')
    # ---------------------------------------------------------------- DRC, Methodik
    w('### DRC und Methodik (informativ, kein Abnahmekriterium)')
    w('')
    for fn, title in (('drc.rpt', '`report_drc`'), ('methodology.rpt', '`report_methodology`')):
        pth = os.path.join(REP, fn)
        if not os.path.exists(pth):
            continue
        rows_ = re.findall(r'^\|\s*([A-Z]+-\d+)\s*\|\s*(\w+)\s*\|\s*(.*?)\s*\|\s*(\d+)\s*\|', rd(pth), re.M)
        w('%s: %s.' % (title, ', '.join('%s (%s, %s) × %s' % (r[0], r[1], r[2], r[3]) for r in rows_) or 'keine Regel'))
        w('')
    t18 = timing18_stifte(os.path.join(REP, 'methodology.rpt'))
    w('Einordnung: REQP-1839/1840 – Steuereingänge von Block-RAMs an `hnap_top/rst_sr_reg[1]` (Register mit '
      'asynchronem Preset aus `rst_n`; `rst_n` ist hier FCLK0-synchron und wirkt nur beim PS-Reset; Hinweis an AP-40, '
      '`docs/abweichungen/ap41.md` §8); CHECK-3 – Berichtsgrenze von 20 Treffern je Regel bei REQP-1840 erreicht; '
      'HPDR-1/RPBF-3 – nur im Bau vor AP-42 (je 1 × `gpio_ctl[0]`, mit `PTT_GPIO_CTL0 = 1` nur als Ausgang benutzt); '
      'mit der Vorgabe `PTT_GPIO_CTL0 = 0` ist `gpio_ctl[0]` ein echter Tristate-Stift (EMIO 40), im Neubau oben ohne '
      'diese Regeln; '
      'TIMING-18 ' + t18 + ' ohne Ein-/Ausgangsverzögerung (wie openwifi/ADI; Abgleich der LVDS-Schnittstelle zur '
      'Laufzeit über IDELAY/`dig_tune`, D07 §2.1); DPIP/DPOP/AVAL – '
      'DSP-Pipelining-Hinweise.')
    w('')
    # ---------------------------------------------------------------- Ergebnisdateien
    w('## 5. Ergebnisdateien')
    w('')
    for f in ('hnap_libresdr.bit', 'hnap_libresdr.bit.bin', 'hnap_libresdr.xsa'):
        p = os.path.join(OUT, f)
        if os.path.exists(p):
            h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
            w('- `tb/ap41/build/out/%s`: %d Byte, SHA-256 `%s`' % (f, os.path.getsize(p), h[:16]))
    w('- Der Bitstrom wird nicht eingecheckt; `make -C tb/ap41 all` erzeugt ihn neu (frisches Projekt, kein '
      'Zwischenstand). Gleichwertig von Hand: `vivado -mode batch -source board/scripts/build_hw.tcl -tclargs '
      'OUT=<dir>` (Vorgabe `board/build`).')
    w('')
    # ---------------------------------------------------------------- Gegenproben
    if s.get('probes'):
        w('## 6. Gegenproben am Prüfer')
        w('')
        w('| Gegenprobe | Verfälschung | erwartet scheitert | tatsächlich gescheitert |')
        w('|---|---|---|---|')
        for pid, desc, exp, failed in s['probes']:
            w('| %s | %s | `%s` | %s |' % (pid, desc, exp, ', '.join('`%s`' % x for x in failed)))
        w('')
    # ---------------------------------------------------------------- OFFEN
    w('## 7. OFFEN')
    w('')
    OFFEN[:] = [o.replace('@ZEITRESERVE@', zeitreserve(os.path.join(REP, 'summary.txt'))) for o in OFFEN]
    for o in OFFEN:
        w('%d. %s' % (OFFEN.index(o) + 1, o))
    w('')
    w('## 8. Einzelprüfungen')
    w('')
    w('```')
    for i in items:
        w('%s %s %s %s' % (i['grp'], 'PASS' if i['ok'] else ('FAIL' if i['hart'] else 'INFO'), i['id'],
                           str(i['gemessen'])[:400]))
    w('```')
    with open(os.path.join(HERE, 'RESULT.md'), 'w') as f:
        f.write('\n'.join(L) + '\n')
    print('RESULT.md geschrieben (%d Zeilen)' % len(L))


OFFEN = [
    '**Am Gerät nicht geprüft** (AP-60): Bitstrom laden, `ID` lesen, `STAT_LCLK_HZ`, `STAT_STROBE`, Interrupt über '
    'UIO, DAC-/ADC-Register der IP. Bauform und Speedgrade (CLG400, −1) sind aus den Board-Quellen übernommen, am '
    'Gerät nicht bestätigt (ARCH §16 Nr. 1–3).',
    '**PTT-Stift:** T10 = AD9363 CTRL_IN0 laut Schaltplan, keine PTT-Leitung auf der Platine; Vorgabe '
    '`PTT_GPIO_CTL0 = 0`; optionaler PTT-Ausgang `ptt_ext` an G15 mit `PTT_EXT_G15 = 1` (docs/11:148-164; AP-42, '
    '`docs/abweichungen/ap42.md`). Die Wirkung von T10 als Tristate und der Pegel an G15 sind nur am Gerät prüfbar.',
    '**ARCH §17 W1** (FMT_M1-ROMs nach `rtl/rom/`, `tools/gen_roms.py`) ist **[Stufe 4] erledigt**: das Bauskript '
    'trägt `rtl/rom/*.hex` und (NG) `../ng/rtl/rom/*.hex` als Memory Files ein (Liste `reports/rom_files.txt`); '
    '`d_rom_dateien` prüft, dass Vivado jede ROM-Datei der `ng_top`-Parameter gelesen hat, `d_rom_nicht_null`, '
    'dass keine gelesene Datei nur Nullen enthält.',
    '**Linux-Seite** (DT-Knoten `hnap_phy@43c00000` als UIO mit `interrupts = <0 29 4>` bei `DIRECT`, Entfernen '
    'der openwifi-Knoten inkl. `i2c@41600000` – im HNAP-Entwurf gibt es kein PL-IIC –, Laden über den '
    'FPGA-Manager): AP-50/AP-60. Die PS7-Parameter wirken nur über einen FSBL aus dieser `.xsa` (D07 §6); beim '
    'Laden zur Laufzeit gilt die PS-Konfiguration des Boot-Abbilds (identisch bis auf die vier Abweichungen, die '
    'nur PL-seitige Ports betreffen).',
    '**Eingangs-/Ausgangsverzögerungen** der LVDS-Schnittstelle sind wie im openwifi- und ADI-Entwurf nicht '
    'vorgegeben (Abgleich zur Laufzeit über IDELAY/`dig_tune`, D07 §2.1); `report_timing_summary` führt diese '
    'Stifte als „unconstrained“.',
    '**Zeitreserve klein:** @ZEITRESERVE@ (§2, `build/out/reports/summary.txt`). Spätere '
    'RTL-Änderungen können den Bau kippen; dann zuerst die Pfade in `impl_timing.rpt` lesen. NG: `rx_clk` ist '
    'ab Stand M2 mit 6,250 ns (160 MHz) vorgegeben statt 4 ns (Betrieb 8,192 MHz); den Abgleich `dig_tune` beim '
    'Binden deckt die Zeitanalyse damit bis 40 MS/s (am Gerät belegt, docs/11 B8), nicht bei 61,44 MS/s '
    '(`l_clk` 245,76 MHz).',
    'Der Lauf mit `HNAP_DBG = 0` (Produktiv-Bitstrom ohne Debug-Infrastruktur) ist kein Abnahmekriterium; '
    'Ergebnis nur, wenn mit `make -C tb/ap41 nodbg` gefahren (Zeile N in §1).',
]

if __name__ == '__main__':
    main()
