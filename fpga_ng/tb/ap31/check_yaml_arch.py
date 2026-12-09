#!/usr/bin/env python3
"""check_yaml_arch.py - gleicht rtl/hnap_regs.yaml mit dem Text von ARCHITEKTUR.md §8 ab (AP-31)

NG-Stand: geprüft wird ng/rtl/ng_regs.yaml gegen docs/ARCHITEKTUR.md dieses Baums. Zusätzlich (Abschnitt "NG" unten):
USERTAB-Felder und die 15 Paketgrößen der TXMEM-Zeile in §8.1, VERSION-Vorgabe, FEATURES-Sollwerte von ng_top und der
Betriebswert von NG_CFG im Text von §8.2, Kopf 0xA6 der NG-Datenpakete in §8.3.
Stand C1 (ng/fpga/c1_naht.md §9): VERSION-Vorgabe 0x0003_0000 und die Sollwerte 0x0003_0000 / 0xBF / 0xA3 von ng_top im
Text von §8.2 (die Angaben zum Stand M2 stehen dort weiter und werden weiter geprüft), Betriebswert 0x312 von hnap_ng
(NG_CFG.sw_en), FEATURES Bit 7 sw; die Bereichszeile CNT_* gilt nur für die Register mit CNT_ in ihrem Adressbereich
(die sechs neuen Zähler 0x180 … 0x194 haben eigene Zeilen); Kopf 0xA7 mit 6 Worten (rxq_c) und das Kopfwort W5 in §8.3.
Stand C2 (ng/fpga/c2_naht.md §6, §7; Arbeitspaket C2.5): VERSION-Vorgabe 0x0004_0000 (die Angaben zu M2 und C1 stehen im
Text weiter und werden weiter geprüft), Sollwerte 0x0004_0000 / 0x1BF / 0x1A3 von ng_top, Betriebswert 0x372 von hnap_ng
(harq_en, ton_en), FEATURES Bit 8 ton_harq, Zähler CNT_TON 0x198 / CNT_HARQ_KOMB 0x19C, UE_TON (Schreibmaske 0x3F33 aus
den Feldern), NG_TON (Reset 0x003C2480 in YAML und Text), NG_HARQ (clr [31]), Typ 8 TON in rxq.types und rxq_c.types,
Verlustkode 5 NICHT_HOERBAR in rxq_c.verloren und Typ 8 mit 52 Nutzbytes im Text von §8.3.
Stand C3 (ng/fpga/c3_naht.md §9, §10; Arbeitspaket C3.5): VERSION-Vorgabe 0x0005_0000 (die Angaben zu M2, C1, C2 stehen im
Text weiter und werden weiter geprüft), Sollwerte 0x0005_0000 / 0x5BF / 0x5A3 von ng_top, FEATURES Bit 10 c3, SYNC_CFO_ROH
0x148, NG_SYNC 0x154 (Reset 0x00010410 in YAML und Text, Felder und Zugriffsarten, Schreibmaske 0x8001_3F1F), SYNC_ST
0x158, Zähler 0x15C … 0x16C, SW_TAB0 und SW_TAB1 je mit sb_valid [12] (rwlc) und sb_l [31:24] (Schreibmaske 0xFF7F1FFF),
NG_UE_ID.sb_lesen [18], Typ 11 SB und 12 RA in rxq.types und rxq_c.types, sb_bytes 8, ra_bytes 5, w5_ra.rach_timing
[31:16] und die Typen 11/12 im Text von §8.3.
Stand C4 (ng/fpga/c4_naht.md §6; Paket C4.10): VERSION-Vorgabe 0x0006_0000, FEATURES Bit 9 stell, neue Register CNT_SOND,
CNT_KTX_NEU, NG_KTX_CFG, NG_TA, NG_PEGEL, NG_STELL_AB, NG_MITTEL_LO/HI, RX_SOND (Adresse, Reset, Felder, Schreibmaske),
NG_FREQ 0x178 nicht in YAML, neue Felder in UE_TON (Maske 0x3F37), NG_UE_ID (Maske 0x01F7FFFF) und NG_KTX_ST.

Geprueft wird gegen die Tabellen in ARCH §8.1 und §8.2 (nur gelesen):
  - jedes Adressfenster: Name und Offset
  - jede Registerzeile: Offset, Name, Zugriffsart (RO/RW/W1C/WO)
  - jede Feldangabe der Form `[hi:lo] name`, `[n] name` bzw. `[hi:lo]`/`[n]` in der Zeile:
    in der YAML-Datei gibt es im selben Register ein Feld mit genau diesen Bitgrenzen
    (und, wenn der Name in den Backticks steht, mit diesem Namen)
  - Bitlisten "0 `SF_TICK`, 1 `RXQ_NE` ..." (IRQ_STATUS, ERR_STATUS): Bitnummer und Name
  - im ARCH-Text genannte Vorgaben: SCHED 40/2/136, SYNC_THR 32113/23593, ID 0x484E4150
  - umgekehrt: jedes YAML-Register steht in ARCH (CNT_* als Bereich 0x100-0x13C)
Stand C3 Stufe 3 (C3.19): ohne Abschnitt usertab darf ARCH §8.1 keine USERTAB-Zeile mehr führen (entfallene Fenster und
Register stehen dort durchgestrichen und zählen nicht); der Bereich CNT_* steht in zwei Zeilen 0x100–0x104 und 0x110–0x138.
  - YAML in sich: keine ueberlappenden Felder/Offsets, Reset nur in definierten Bits
Ausgabe: eine Zeile je Befund, zuletzt "HNAP_YAML_ARCH <PASS|FAIL> zeilen=<n> felder=<n> fehler=<n>".
Exit 0 nur ohne Befund.  Aufruf: check_yaml_arch.py <hnap_regs.yaml> <ARCHITEKTUR.md> [bericht]
"""
import re
import sys

import yaml


def main():
    with open(sys.argv[1]) as f:
        y = yaml.safe_load(f)
    with open(sys.argv[2]) as f:
        txt = f.read()
    errs = []
    regs = {r['name']: r for r in y['registers']}
    seen = set()
    n_rows = 0
    n_fields = 0

    s81 = txt[txt.index('### 8.1 Adressfenster'):txt.index('### 8.2 Register')]
    s82 = txt[txt.index('### 8.2 Register'):txt.index('### 8.3 RXQ-Paketformat')]

    # ---- §8.1
    wins = {w['name']: w for w in y['windows']}
    found = 0
    for line in s81.splitlines():
        mo = re.match(r'\| `(0x[0-9A-Fa-f]+)` \| (\w+) \|', line)
        if not mo:
            continue
        found += 1
        off, name = int(mo.group(1), 16), mo.group(2)
        if name not in wins:
            errs.append('Fenster %s fehlt in YAML' % name)
        elif wins[name]['offset'] != off:
            errs.append('Fenster %s: Offset YAML %#x, ARCH %#x' % (name, wins[name]['offset'], off))
    if found != len(wins):
        errs.append('Fensterzahl: ARCH %d, YAML %d' % (found, len(wins)))
    ws = sorted(y['windows'], key=lambda w: w['offset'])
    for a, b in zip(ws, ws[1:]):
        if a['offset'] + a['size'] > b['offset']:
            errs.append('Fenster %s und %s ueberlappen' % (a['name'], b['name']))
    if ws[-1]['offset'] + ws[-1]['size'] > y['size']:
        errs.append('Fenster %s ragt ueber die Groesse hinaus' % ws[-1]['name'])

    # ---- §8.2
    acc_map = {'RO': 'ro', 'RW': 'rw', 'W1C': 'w1c', 'WO': 'wo'}
    for line in s82.splitlines():
        cells = [c.strip() for c in line.split('|')]
        if len(cells) < 6 or not cells[1].startswith('0x'):
            continue
        n_rows += 1
        offs_txt, names_txt, acc_txt, ftxt = cells[1], cells[2], cells[3], '|'.join(cells[4:-1])
        if '–' in offs_txt:                       # Bereich CNT_*
            lo, hi = [int(v, 16) for v in offs_txt.split('–')]
            cn = [r for r in y['registers'] if r['name'].startswith('CNT_') and lo <= r['offset'] <= hi]    # C1: nur dieser Bereich
            if sorted(r['offset'] for r in cn) != list(range(lo, hi + 4, 4)):
                errs.append('CNT_*: YAML deckt %#x-%#x nicht lueckenlos' % (lo, hi))
            for r in cn:
                seen.add(r['name'])
                if r['access'] != 'ro':
                    errs.append('%s: Zugriffsart' % r['name'])
            continue
        offs = [int(v, 16) for v in offs_txt.split('/')]
        raw = [v.strip().strip('`') for v in names_txt.split('/')]
        names = [raw[0]]
        for extra in raw[1:]:
            if extra.startswith('_'):             # `T_ABS_LO` / `_HI`
                names.append(raw[0][:raw[0].rindex('_')] + extra)
            else:                                 # `TX_DESC0` / `1`
                names.append(raw[0][:-len(extra)] + extra)
        accs = [acc_map[v.strip()] for v in acc_txt.split('/')]
        if len(accs) == 1:
            accs = accs * len(names)
        if not (len(offs) == len(names) == len(accs)):
            errs.append('Zeile nicht lesbar: %s' % line[:60])
            continue
        rowregs = []
        for off, name, acc in zip(offs, names, accs):
            r = regs.get(name)
            if r is None:
                errs.append('Register %s (ARCH %#05x) fehlt in YAML' % (name, off))
                continue
            seen.add(name)
            rowregs.append(r)
            if r['offset'] != off:
                errs.append('%s: Offset YAML %#05x, ARCH %#05x' % (name, r['offset'], off))
            if r['access'] != acc:
                errs.append('%s: Zugriffsart YAML %s, ARCH %s' % (name, r['access'], acc))
        allf = [(r['name'], f) for r in rowregs for f in r['fields']]
        # Feldangaben `[hi:lo] name` / `[n] name` / `[hi:lo]`
        for mo in re.finditer(r'`\[(\d+)(?::(\d+))?\](?: ([A-Za-z_]\w*))?`', ftxt):
            hi = int(mo.group(1))
            lo = int(mo.group(2)) if mo.group(2) is not None else hi
            fname = mo.group(3)
            n_fields += 1
            cand = [(rn, f) for rn, f in allf if f['lsb'] == lo and f['width'] == hi - lo + 1]
            if not cand:
                errs.append('%s: Feld [%d:%d] %s aus ARCH fehlt in YAML' % (names[0], hi, lo, fname or ''))
            elif fname and not any(f['name'].lower() == fname.lower() for _, f in cand):
                errs.append('%s: Feld [%d:%d] heisst in YAML %s, in ARCH %s'
                            % (names[0], hi, lo, cand[0][1]['name'], fname))
        # Bitlisten "0 `SF_TICK`, 1 `RXQ_NE`"
        if names[0] in ('IRQ_STATUS', 'ERR_STATUS'):
            bits = re.findall(r'(\d+) `(\w+)`', ftxt)
            for b, fname in bits:
                n_fields += 1
                cand = [f for _, f in allf if f['lsb'] == int(b) and f['width'] == 1]
                if not cand or cand[0]['name'].lower() != fname.lower():
                    errs.append('%s: Bit %s %s stimmt nicht mit YAML' % (names[0], b, fname))
            if len(bits) != len(allf):
                errs.append('%s: ARCH nennt %d Bits, YAML %d' % (names[0], len(bits), len(allf)))

    for r in y['registers']:
        if r['name'] not in seen:
            errs.append('Register %s steht in YAML, aber nicht in ARCH §8.2' % r['name'])

    # ---- Vorgaben aus dem ARCH-Text
    def fget(reg, fld):
        r = regs[reg]
        f = [x for x in r['fields'] if x['name'] == fld][0]
        return (r['reset'] >> f['lsb']) & ((1 << f['width']) - 1)
    for reg, fld, val, pat in (('SCHED', 'sched_sym', 40, r'`\[5:0\] SCHED_SYM` \(Vorgabe 40\)'),
                               ('SCHED', 'latch_lead', 2, r'`\[11:8\] LATCH_LEAD` \(Vorgabe 2\)'),
                               ('SCHED', 'smp_tick_n', 136, r'`\[28:16\] SMP_TICK_N` \(Vorgabe 136\)'),
                               ('SYNC_THR', 's0_thr2', 32113, r'32 113/64 = 501,7656'),
                               ('SYNC_THR', 's1_thr2', 23593, r'23 593/64 = 368,6406'),
                               ('ID', 'id', 0x484E4150, r'`0x484E4150`')):
        n_fields += 1
        if not re.search(pat, s82):
            errs.append('ARCH-Text fuer Vorgabe %s.%s nicht gefunden' % (reg, fld))
        if fget(reg, fld) != val:
            errs.append('%s.%s: Reset YAML %d, ARCH %d' % (reg, fld, fget(reg, fld), val))
    if 'Vorgabe alle 0' not in s82 or regs['COMPAT']['reset'] != 0:
        errs.append('COMPAT: Vorgabe')

    # ---- NG: Angaben, die nur im NG-Stand vorkommen
    s83 = txt[txt.index('### 8.3 RXQ-Paketformat'):txt.index('### 8.4')] if '### 8.4' in txt else txt[txt.index('### 8.3 RXQ-Paketformat'):]
    ut_row = [l for l in s81.splitlines() if re.match(r'\| `0x03000` \| USERTAB \|', l)]
    if 'usertab' not in y:                      # C3 Stufe 3 (C3.19): USERTAB entfällt - ARCH darf es nicht mehr führen
        if ut_row:
            errs.append('USERTAB: YAML ohne Abschnitt usertab, ARCH §8.1 führt das Fenster noch')
    elif len(ut_row) != 1:
        errs.append('USERTAB-Zeile in §8.1 nicht gefunden')
    else:
        soll = ut_row[0].split('**[NG]**')[0]                   # gültige Belegung steht vor der Marke, HNAP dahinter
        utf = {f['name']: f for f in y['usertab']['fields']}
        gef = re.findall(r'`\[(\d+)(?::(\d+))?\] (\w+)`', soll)
        if len(gef) != len(utf):
            errs.append('USERTAB: ARCH nennt %d Felder, YAML %d' % (len(gef), len(utf)))
        for hi, lo, name in gef:
            n_fields += 1
            lo = int(lo) if lo else int(hi)
            f = utf.get(name)
            if f is None or f['lsb'] != lo or f['width'] != int(hi) - lo + 1:
                errs.append('USERTAB: Feld [%s:%d] %s aus ARCH stimmt nicht mit YAML' % (hi, lo, name))
    tm_row = [l for l in s81.splitlines() if re.match(r'\| `0x02000` \| TXMEM \|', l)]
    mo = re.search(r'\*\*\[NG\]\*\* Längen ([0-9/]+) Bytes für Stufe 0…14', tm_row[0]) if len(tm_row) == 1 else None
    n_fields += 1
    if not mo or [int(v) for v in mo.group(1).split('/')] != list(y['txmem']['tbs_bytes']):
        errs.append('TXMEM: Paketgrößen der Stufen 0…14 in ARCH §8.1 stimmen nicht mit YAML txmem.tbs_bytes')
    for pat, was in ((r'`ng_axil_regs` mit Vorgabe `0x0002_0000` bzw\. 0', 'VERSION-Vorgabe von ng_axil_regs'),
                     (r'`VERSION` = `0x0002_0000`, `FEATURES` = `0x3F` bei `HNAP_DBG = 1`, `0x23` bei `HNAP_DBG = 0`',
                      'Sollwerte VERSION/FEATURES von ng_top'),
                     (r'Betriebswert `0x302`', 'Betriebswert NG_CFG'),
                     # C1
                     (r'\*\*\[C1\]\*\* Vorgabe\s+von `VERSION` in `ng_axil_regs` und `ng_regs.yaml` jetzt `0x0003_0000`',
                      'C1: VERSION-Vorgabe von ng_axil_regs'),
                     (r'Soll für `ng_top` ab C1 `0x0003_0000` und `FEATURES` =\s+`0xBF` bei `HNAP_DBG = 1`, `0xA3` bei '
                      r'`HNAP_DBG = 0`', 'C1: Sollwerte VERSION/FEATURES von ng_top'),
                     (r'setzt zusätzlich Bit 4 \(`0x312`', 'C1: Betriebswert NG_CFG von hnap_ng'),
                     # C2
                     (r'\*\*\[C2\]\*\* Vorgabe von `VERSION` in `ng_axil_regs` und `ng_regs.yaml` jetzt `0x0004_0000`',
                      'C2: VERSION-Vorgabe von ng_axil_regs'),
                     (r'Soll für `ng_top` ab C2 `0x0004_0000` und `FEATURES` =\s+`0x1BF` bei `HNAP_DBG = 1`, `0x1A3` bei '
                      r'`HNAP_DBG = 0`', 'C2: Sollwerte VERSION/FEATURES von ng_top'),
                     (r'mit HARQ und Tönen schreibt `0x372`', 'C2: Betriebswert NG_CFG von hnap_ng'),
                     (r'Reset `0x003C_2480`', 'C2: Reset von NG_TON'),
                     (r'Schreibmaske `0x0000_3F33`', 'C2: Schreibmaske von UE_TON'),
                     # C3
                     (r'\*\*\[C3\]\*\* Vorgabe von `VERSION` in `ng_axil_regs` und `ng_regs.yaml` jetzt `0x0005_0000`',
                      'C3: VERSION-Vorgabe von ng_axil_regs'),
                     (r'Soll für `ng_top` ab C3 \(Stufe 1 und 2\) `0x0005_0000` und\s+`FEATURES` = `0x5BF` bei '
                      r'`HNAP_DBG = 1`, `0x5A3` bei `HNAP_DBG = 0`', 'C3: Sollwerte VERSION/FEATURES von ng_top'),
                     (r'Reset `0x0001_0410`', 'C3: Reset von NG_SYNC'),
                     (r'Schreibmaske `0x8001_3F1F`', 'C3: Schreibmaske von NG_SYNC'),
                     (r'Schreibmaske `0xFF7F_1FFF`', 'C3: Schreibmaske von SW_TAB')):
        n_fields += 1
        if not re.search(pat, s82):
            errs.append('ARCH-Text fehlt: %s' % was)
    if regs['VERSION']['reset'] != 0x00060000 or regs['NG_CFG']['reset'] != 0 or regs['NG_CFG']['offset'] != 0x150:   # C1: war 0x00020000; C2: war 0x00030000; C3: war 0x00040000; C4: war 0x00050000
        errs.append('VERSION/NG_CFG: Reset oder Offset in YAML')
    nc = {f['name']: f for f in regs['NG_CFG']['fields']}
    if (2 << nc['bc_stufe']['lsb']) | (1 << nc['win_en']['lsb']) | (1 << nc['txlp_en']['lsb']) != 0x302:
        errs.append('NG_CFG: Betriebswert 0x302 passt nicht zu den Feldlagen der YAML-Datei')
    # C1: sw_en, FEATURES.sw, Reset von RX_DESC (Stufe 15 = kein Empfang) und die sechs neuen Zähler
    if 0x302 | (1 << nc['sw_en']['lsb']) != 0x312:
        errs.append('NG_CFG: Betriebswert 0x312 passt nicht zur Lage von sw_en in der YAML-Datei')
    fs = {f['name']: f for f in regs['FEATURES']['fields']}
    if 'sw' not in fs or fs['sw']['lsb'] != 7 or fs['sw']['width'] != 1:
        errs.append('FEATURES: Bit 7 sw fehlt in YAML')
    for n in ('RX_DESC0_LO', 'RX_DESC0_HI', 'RX_DESC1_LO', 'RX_DESC1_HI'):
        n_fields += 1
        if n not in regs or regs[n]['reset'] != 0xF000F000:
            errs.append('%s: Reset in YAML nicht 0xF000F000' % n)
    if 'Reset `0xF000F000`' not in s82:
        errs.append('ARCH-Text fehlt: Reset von RX_DESC')
    cneu = ['CNT_SW_TREFFER', 'CNT_SW_LEER', 'CNT_VERLOREN_FENSTER', 'CNT_VERLOREN_STAU', 'CNT_VERLOREN_AUFTRAG',
            'CNT_VERLOREN_DEKODER']
    if [regs[n]['offset'] if n in regs else None for n in cneu] != list(range(0x180, 0x198, 4)):
        errs.append('Zähler C1: Namen/Adressen 0x180 … 0x194 in YAML')
    # C2: Betriebswert 0x372 aus den Feldlagen, FEATURES Bit 8, zwei Zähler, UE_TON, NG_TON, NG_HARQ (c2_naht.md §6)
    def fmask(reg, name):
        f = [x for x in regs[reg]['fields'] if x['name'] == name]
        return (((1 << f[0]['width']) - 1) << f[0]['lsb']) if f else None
    n_fields += 1
    if 0x312 | (1 << nc['harq_en']['lsb']) | (1 << nc['ton_en']['lsb']) != 0x372:
        errs.append('NG_CFG: Betriebswert 0x372 passt nicht zu den Lagen von harq_en/ton_en in der YAML-Datei')
    n_fields += 1
    if 'ton_harq' not in fs or fs['ton_harq']['lsb'] != 8 or fs['ton_harq']['width'] != 1:
        errs.append('FEATURES: Bit 8 ton_harq fehlt in YAML')
    n_fields += 1
    if [regs[n]['offset'] if n in regs else None for n in ('CNT_TON', 'CNT_HARQ_KOMB')] != [0x198, 0x19C]:
        errs.append('Zähler C2: CNT_TON 0x198 / CNT_HARQ_KOMB 0x19C in YAML')
    n_fields += 1
    if 'UE_TON' not in regs or regs['UE_TON']['offset'] != 0x1E0 or regs['UE_TON']['reset'] != 0:
        errs.append('UE_TON: Offset 0x1E0 oder Reset 0 in YAML')
    else:
        wm = sum(fmask('UE_TON', f['name']) for f in regs['UE_TON']['fields']
                 if f.get('access', regs['UE_TON']['access']) in ('rw', 'rwhc', 'rwlc'))
        sr = [f for f in regs['UE_TON']['fields'] if f['name'] == 'sr']
        if wm != 0x3F37 or not sr or sr[0].get('access') != 'rwhc':                 # C4: + sond [2] (war 0x3F33)
            errs.append('UE_TON: Schreibmaske 0x%X statt 0x3F37 oder sr nicht rwhc' % wm)
    n_fields += 1
    if 'NG_TON' not in regs or regs['NG_TON']['offset'] != 0x1F0 or regs['NG_TON']['reset'] != 0x003C2480:
        errs.append('NG_TON: Offset 0x1F0 oder Reset 0x003C2480 in YAML')
    n_fields += 1
    if ('NG_HARQ' not in regs or regs['NG_HARQ']['offset'] != 0x1F4 or fmask('NG_HARQ', 'clr') != 0x80000000
            or [f.get('access') for f in regs['NG_HARQ']['fields']] != ['ro', 'ro', 'ro', 'wp']):
        errs.append('NG_HARQ: Offset 0x1F4, clr [31] wp, ndi/bekannt/gilt ro in YAML')
    # C3: FEATURES Bit 10, SYNC_CFO_ROH, NG_SYNC, SYNC_ST, fünf Zähler, SW_TAB.sb_valid/sb_l, NG_UE_ID.sb_lesen (c3_naht.md §9)
    def flage(reg, name):
        f = [x for x in regs[reg]['fields'] if x['name'] == name] if reg in regs else []
        return (f[0]['lsb'], f[0]['width'], f[0].get('access')) if f else None

    def wmaske(reg):
        return sum(((1 << f['width']) - 1) << f['lsb'] for f in regs[reg]['fields']
                   if f.get('access', regs[reg]['access']) in ('rw', 'rwhc', 'rwlc', 'wp'))
    n_fields += 1
    if 'c3' not in fs or fs['c3']['lsb'] != 10 or fs['c3']['width'] != 1:
        errs.append('FEATURES: Bit 10 c3 fehlt in YAML')
    n_fields += 1
    if ('SYNC_CFO_ROH' not in regs or regs['SYNC_CFO_ROH']['offset'] != 0x148 or regs['SYNC_CFO_ROH']['access'] != 'ro'
            or regs['SYNC_CFO_ROH']['reset'] != 0 or flage('SYNC_CFO_ROH', 'dtheta') != (0, 32, None)):
        errs.append('SYNC_CFO_ROH: Offset 0x148, ro, Reset 0, dtheta [31:0] in YAML')
    n_fields += 1
    if ('NG_SYNC' not in regs or regs['NG_SYNC']['offset'] != 0x154 or regs['NG_SYNC']['access'] != 'rw'
            or regs['NG_SYNC']['reset'] != 0x00010410
            or [flage('NG_SYNC', n) for n in ('halt', 'fenster', 'ra_vorw', 'neu')]
            != [(0, 5, None), (8, 6, None), (16, 1, None), (31, 1, 'wp')]
            or len(regs['NG_SYNC']['fields']) != 4 or wmaske('NG_SYNC') != 0x80013F1F):
        errs.append('NG_SYNC: Offset 0x154, Reset 0x00010410, halt/fenster/ra_vorw rw, neu [31] wp (Maske 0x80013F1F) in YAML')
    n_fields += 1
    if ('SYNC_ST' not in regs or regs['SYNC_ST']['offset'] != 0x158 or regs['SYNC_ST']['access'] != 'ro'
            or regs['SYNC_ST']['reset'] != 0
            or [flage('SYNC_ST', n) for n in ('frei', 'zustand', 'dt', 'dt_abgel', 'letzte')]
            != [(0, 5, None), (5, 3, None), (8, 8, None), (16, 8, None), (24, 3, None)]):
        errs.append('SYNC_ST: Offset 0x158, ro, Felder frei/zustand/dt/dt_abgel/letzte in YAML')
    n_fields += 1
    csy = ['CNT_SYNC_FREI', 'CNT_SYNC_ABGEL', 'CNT_SYNC_VERLUST', 'CNT_SYNC_DET', 'CNT_SYNC_S1FEHL']
    if ([regs[n]['offset'] if n in regs else None for n in csy] != list(range(0x15C, 0x170, 4))
            or any(regs[n]['access'] != 'ro' for n in csy if n in regs)):
        errs.append('Zähler C3: Namen/Adressen 0x15C … 0x16C in YAML')
    for n in ('SW_TAB0', 'SW_TAB1'):                    # je Register (die ARCH-Zeile deckt beide gemeinsam)
        n_fields += 1
        if (flage(n, 'sb_valid') != (12, 1, 'rwlc') or flage(n, 'sb_l') != (24, 8, None)
                or flage(n, 'ring_l') != (16, 7, None) or wmaske(n) != 0xFF7F1FFF):
            errs.append('%s: sb_valid [12] rwlc, sb_l [31:24], ring_l [22:16] (Maske 0xFF7F1FFF) in YAML' % n)
    n_fields += 1
    if flage('NG_UE_ID', 'sb_lesen') != (18, 1, None) or wmaske('NG_UE_ID') != 0x01F7FFFF:     # C4: + gruppe, g_gilt (war 0x7FFFF)
        errs.append('NG_UE_ID: sb_lesen [18] (Maske 0x01F7FFFF) in YAML')
    # C4: FEATURES Bit 9, neue Register mit Adresse, Reset, Feldlagen, Zugriffsarten und Schreibmaske (c4_naht.md §6)
    n_fields += 1
    if 'stell' not in fs or fs['stell']['lsb'] != 9 or fs['stell']['width'] != 1:
        errs.append('FEATURES: Bit 9 stell fehlt in YAML')
    for n, off, rst, wmk, fl in (
            ('CNT_SOND', 0x0F0, 0, 0, [('cnt', 0, 32, None)]),
            ('CNT_KTX_NEU', 0x0F4, 0, 0, [('cnt', 0, 32, None)]),
            ('NG_KTX_CFG', 0x14C, 0x20, 0xF37, [('mitteln', 0, 1, None), ('ktx_bs', 1, 1, None), ('pu_mitte', 2, 1, None),
                                               ('sh_max', 4, 2, None), ('tau_sprung', 8, 4, None)]),
            ('NG_TA', 0x170, 0, 0xFFFF, [('soll', 0, 16, None), ('ist', 16, 16, 'ro')]),
            ('NG_PEGEL', 0x174, 0, 0x7F, [('soll', 0, 7, None), ('ist', 16, 7, 'ro')]),
            ('NG_STELL_AB', 0x17C, 0, 0x8007FFFF, [('sf', 0, 3, None), ('frame', 3, 16, None), ('wirksam', 30, 1, 'ro'),
                                                   ('scharf', 31, 1, 'rwhc')]),
            ('NG_MITTEL_LO', 0x1B8, 0, 0xFFFFFFFF, [('mittel', 0, 32, None)]),
            ('NG_MITTEL_HI', 0x1BC, 0, 0xFFFFFFFF, [('mittel', 0, 32, None)]),
            ('RX_SOND', 0x1C0, 0, 0xBFBF, [('nutzer0', 0, 6, None), ('valid0', 7, 1, 'rwlc'), ('nutzer1', 8, 6, None),
                                           ('valid1', 15, 1, 'rwlc')])):
        n_fields += 1
        if (n not in regs or regs[n]['offset'] != off or regs[n]['reset'] != rst
                or [flage(n, f[0]) for f in fl] != [f[1:] for f in fl] or len(regs[n]['fields']) != len(fl)
                or wmaske(n) != wmk):
            errs.append('%s: Offset/Reset/Felder/Schreibmaske in YAML nicht wie c4_naht.md §6' % n)
    n_fields += 1
    if 0x178 in [r['offset'] for r in y['registers']]:
        errs.append('NG_FREQ 0x178 ist reserviert und steht nicht in YAML')
    n_fields += 1
    if (flage('UE_TON', 'sond') != (2, 1, 'rwhc') or flage('UE_TON', 'sond_st') != (30, 1, 'ro')
            or flage('NG_UE_ID', 'gruppe') != (20, 4, None) or flage('NG_UE_ID', 'g_gilt') != (24, 1, None)
            or [flage('NG_KTX_ST', f) for f in ('n', 'm', 'clr', 'hg_neu', 'alle', 'idx', 'idx_akt')]
            != [(0, 4, 'ro'), (4, 4, 'ro'), (8, 1, 'wp'), (9, 1, 'wp'), (10, 1, 'wp'), (16, 6, None), (22, 6, 'ro')]
            or wmaske('NG_KTX_ST') != 0x003F0700):
        errs.append('C4: UE_TON sond/sond_st, NG_UE_ID gruppe/g_gilt oder NG_KTX_ST (Maske 0x003F0700) in YAML')
    # Kopf der NG-Datenpakete: Zeilen "W0  [31:24] 0xA6   [23:20] type ..." gegen rxq_ng der YAML-Datei
    qn = y['rxq_ng']
    for wn in ('w0', 'w1', 'w3', 'w4'):
        zl = [l for l in s83.splitlines() if l.startswith(wn.upper() + ' ')]
        zl = [l for l in zl if ('0xA6' in l or wn != 'w0') and ('durchlaeufe' in l or wn != 'w1') and
              ('tau' in l or wn != 'w3')]
        if len(zl) != 1:
            errs.append('rxq_ng.%s: Zeile in ARCH §8.3 nicht gefunden' % wn)
            continue
        for f in qn[wn]:
            n_fields += 1
            hi, lo = f['lsb'] + f['width'] - 1, f['lsb']
            lage = '[%d:%d]' % (hi, lo) if hi != lo else '[%d]' % hi
            name = {'magic': '0xA6', 'rssi_e_hi': 'E[37:22]'}.get(f['name'], f['name'])
            if not re.search(re.escape(lage) + r'\s+' + re.escape(name) + r'(\s|$)', zl[0]):
                errs.append('rxq_ng.%s.%s: %s %s steht nicht in ARCH §8.3' % (wn, f['name'], lage, name))
    if qn['magic'] != 0xA6 or qn['header_words'] != 5:
        errs.append('rxq_ng: magic/header_words')
    # C1: Pakete 0xA7 (rxq_c): 6 Kopfworte, W0 … W4 wie rxq_ng, W5 Feld für Feld in der Zeile "W5  [31:16] kennung …"
    qc = y.get('rxq_c')
    if not qc or qc['magic'] != 0xA7 or qc['header_words'] != 6 or any(qc[w] != qn[w] for w in ('w0', 'w1', 'w2', 'w3', 'w4')):
        errs.append('rxq_c: magic/header_words/W0 … W4')
    elif not re.search(r'Kopf `0xA7` und \*\*6\*\* Kopfworten', s83):
        errs.append('ARCH-Text fehlt: Kopf 0xA7 mit 6 Kopfworten')
    else:
        zl = [l for l in s83.splitlines() if l.startswith('W5 ') and 'kennung' in l]
        if len(zl) != 1:
            errs.append('rxq_c.w5: Zeile in ARCH §8.3 nicht gefunden')
        else:
            for f in qc['w5']:
                n_fields += 1
                hi, lo = f['lsb'] + f['width'] - 1, f['lsb']
                lage = '[%d:%d]' % (hi, lo) if hi != lo else '[%d]' % hi
                if not re.search(re.escape(lage) + r'\s+' + re.escape(f['name']) + r'(\s|$)', zl[0]):
                    errs.append('rxq_c.w5.%s: %s steht nicht in ARCH §8.3' % (f['name'], lage))
        if qc['types'].get('SW') != 10 or y['rxq']['types'].get('SW') != 10:
            errs.append('rxq_c: Typ SW = 10')
        # C2: Typ 8 TON, Verlustkode 5, 52 Nutzbytes (c2_naht.md §7.6 … §7.8)
        n_fields += 1
        if qc['types'].get('TON') != 8 or y['rxq']['types'].get('TON') != 8:
            errs.append('rxq_c: Typ TON = 8 (rxq_c.types und rxq.types)')
        n_fields += 1
        if qc.get('verloren', {}).get('NICHT_HOERBAR') != 5 or qc.get('ton_bytes') != 52:
            errs.append('rxq_c: verloren NICHT_HOERBAR = 5 oder ton_bytes = 52')
        n_fields += 1
        if not re.search(r'\*\*Typ 8 Ton \(BS, je Tonsymbol T1/T2 genau eines', s83) or '`len` = 52' not in s83 \
                or '5 nicht hörbar' not in s83:
            errs.append('ARCH-Text fehlt: Typ 8 (len 52) oder Verlustkode 5 in §8.3')
        # C3: Typ 11 SB und 12 RA, Nutzdatenlängen 8 und 5, rach_timing in W5[31:16] (c3_naht.md §0 Nr. 6, §10 Nr. 2, 3)
        n_fields += 1
        if (qc['types'].get('SB') != 11 or qc['types'].get('RA') != 12 or y['rxq']['types'].get('SB') != 11
                or y['rxq']['types'].get('RA') != 12):
            errs.append('rxq_c: Typ SB = 11 und RA = 12 (rxq_c.types und rxq.types)')
        n_fields += 1
        if (qc.get('sb_bytes') != 8 or qc.get('ra_bytes') != 5
                or [(f['name'], f['lsb'], f['width']) for f in qc.get('w5_ra', [])] != [('rach_timing', 16, 16)]):
            errs.append('rxq_c: sb_bytes = 8, ra_bytes = 5 oder w5_ra.rach_timing [31:16]')
        n_fields += 1
        if (not re.search(r'\*\*Typ 11 Systemblock \(UE', s83) or not re.search(r'\*\*Typ 12 Anfrage \(BS', s83)
                or '`len` = 8' not in s83 or '`len` = 5' not in s83 or 'W5[31:16] = `rach_timing`' not in s83):
            errs.append('ARCH-Text fehlt: Typ 11 (len 8) oder Typ 12 (len 5, W5[31:16] = rach_timing) in §8.3')

    # ---- YAML in sich
    offs = {}
    for r in y['registers']:
        if r['offset'] in offs or r['offset'] % 4 or r['offset'] >= 0x1000:
            errs.append('%s: Offset doppelt/ungerade' % r['name'])
        offs[r['offset']] = r['name']
        m = 0
        for f in r['fields']:
            fm = ((1 << f['width']) - 1) << f['lsb']
            if m & fm or f['lsb'] + f['width'] > 32:
                errs.append('%s.%s: Feld ueberlappt' % (r['name'], f['name']))
            m |= fm
        if r['reset'] & ~m:
            errs.append('%s: Reset ausserhalb der Felder' % r['name'])

    for e in errs:
        print('BEFUND ' + e)
    res = 'HNAP_YAML_ARCH %s zeilen=%d felder=%d fehler=%d' % ('PASS' if not errs else 'FAIL', n_rows, n_fields, len(errs))
    print(res)
    if len(sys.argv) > 3:
        with open(sys.argv[3], 'w') as f:
            f.write(res + '\n')
    sys.exit(1 if errs else 0)


if __name__ == '__main__':
    main()
