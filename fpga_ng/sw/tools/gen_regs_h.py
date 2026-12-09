#!/usr/bin/env python3
"""gen_regs_h.py - erzeugt sw/hnap_regs.h aus der Registertabelle (AP-31; HNAP-NG: ng/rtl/ng_regs.yaml)

Aufruf: gen_regs_h.py <regs.yaml> <hnap_regs.h>
Die Ausgabe ist deterministisch (kein Datum, Reihenfolge wie in der YAML-Datei).
HNAP-NG (einbau_plan.md §1.5): zusätzlich HNAP_TBS_COUNT (Zahl der Paketgrößen) und, wenn die Tabelle einen
Abschnitt rxq_ng hat, das NG-Paketformat (HNAP_RXQ_NG_*). Im Kommentar steht der Dateiname der Tabelle.
HNAP-NG Stufe C, C3.5 (ng/fpga/c3_naht.md §10 Nr. 7, §17): hat die Tabelle einen Abschnitt rxq_c, folgt er als
letzter Block (HNAP_RXQ_C_*): Magic, Kopflänge, die Felder von W0 … W5, w5_ra und (C4) w5_sond, Pakettypen, Verlustkodes,
Kandidaten, Kennungsarten, Nutzdatenlängen, Lage der Treffer- und Tonfelder. Alles davor bleibt Zeichen für Zeichen
wie bisher; eine Tabelle ohne rxq_c (rtl/hnap_regs.yaml des HNAP-Baums) gibt dieselbe Datei wie vorher.
HNAP-NG Stufe C, C3.19 (Stufe 3): der Abschnitt usertab ist freigestellt (ohne ihn fehlt der Block USERTAB, sonst
Zeichen für Zeichen wie vorher).
Namen (ENTSCHEIDUNG C3.5): HNAP_RXQ_C_MAGIC und HNAP_RXQ_C_HEADER_WORDS wortgleich zu sw/phy_pl.h:312-315 (dort mit
#ifndef geschützt); Felder HNAP_RXQ_C_W<n>_<FELD>_{LSB,WIDTH,MASK}, HNAP_RXQ_C_W5_RA_<FELD>_*; Typen
HNAP_RXQ_C_TYPE_<NAME>; Abschnitte verloren/kand/kennungsart als HNAP_RXQ_C_<ABSCHNITT>_<NAME>; Längen
HNAP_RXQ_C_<NAME> (z. B. HNAP_RXQ_C_SB_BYTES); Trefferfelder zusätzlich _WORT, Tonfelder _BYTE und _BYTES.
"""
import os
import sys

import yaml


def main():
    src, dst = sys.argv[1:3]
    with open(src) as f:
        y = yaml.safe_load(f)
    o = []
    w = o.append
    w('/* hnap_regs.h - PS/PL-Naht der HNAP-PHY (ARCHITEKTUR.md §8)')
    w(' *')
    w(' * ERZEUGT von sw/tools/gen_regs_h.py aus %s - nicht von Hand aendern.' % os.path.basename(src))
    w(' * Offsets sind Byte-Offsets ab HNAP_BASE; alle Zugriffe 32 bit, Little-Endian.')
    w(' */')
    w('#ifndef HNAP_REGS_H')
    w('#define HNAP_REGS_H')
    w('')
    w('#include <stdint.h>')
    w('')
    w('#define HNAP_BASE                 0x%08Xu' % y['base'])
    w('#define HNAP_SIZE                 0x%08Xu' % y['size'])
    w('')
    w('/* Feldzugriff: HNAP_FLD_GET(v, HNAP_CTRL_TB_RUN), HNAP_FLD_PREP(HNAP_SCHED_SCHED_SYM, 40) */')
    w('#define HNAP_FLD_GET(v, f)        ((uint32_t)(((uint32_t)(v) & f##_MASK) >> f##_LSB))')
    w('#define HNAP_FLD_PREP(f, x)       ((uint32_t)(((uint32_t)(x) << f##_LSB) & f##_MASK))')
    w('')
    w('/* ---- Adressfenster (ARCH §8.1) ---- */')
    for win in y['windows']:
        n = win['name']
        w('#define HNAP_WIN_%-20s 0x%05Xu' % (n + '_OFFSET', win['offset']))
        w('#define HNAP_WIN_%-20s 0x%05Xu' % (n + '_SIZE', win['size']))
    w('')
    w('/* ---- TXMEM: Byte i des Transportblocks steht in Bits [8*(i%4)+7 : 8*(i%4)] von Wort i/4 ---- */')
    t = y['txmem']
    w('#define HNAP_TXMEM_PARITY_STRIDE  0x%Xu' % t['parity_stride'])
    w('#define HNAP_TXMEM_SLOT_STRIDE    0x%Xu' % t['slot_stride'])
    w('#define HNAP_TXMEM_OFFSET(par, slot) \\')
    w('    (HNAP_WIN_TXMEM_OFFSET + (uint32_t)(par) * HNAP_TXMEM_PARITY_STRIDE + (uint32_t)(slot) * HNAP_TXMEM_SLOT_STRIDE)')
    w('#define HNAP_TBS_COUNT            %du' % len(t['tbs_bytes']))
    w('#define HNAP_TBS_BYTES_INIT       { %s }   /* Stufe 0..%d, inkl. CRC16 */'
      % (', '.join(str(v) for v in t['tbs_bytes']), len(t['tbs_bytes']) - 1))
    w('')
    if 'usertab' in y:                      # C3 Stufe 3: ng_regs.yaml hat keinen Abschnitt usertab mehr
        w('/* ---- USERTAB: %d Worte ab HNAP_WIN_USERTAB_OFFSET ---- */' % y['usertab']['entries'])
        w('#define HNAP_USERTAB_ENTRIES      %du' % y['usertab']['entries'])
        for f in y['usertab']['fields']:
            emit_field(w, 'USERTAB', f)
        w('')
    w('/* ---- Register (ARCH §8.2) ---- */')
    for r in y['registers']:
        w('')
        w('#define HNAP_REG_%-28s 0x%03Xu   /* %s */' % (r['name'], r['offset'], r['access'].upper()))
        w('#define HNAP_%-32s 0x%08Xu' % (r['name'] + '_RESET', r['reset']))
        for f in r['fields']:
            emit_field(w, r['name'], f)
    q = y['rxq']
    w('')
    w('/* ---- RXQ-Paketformat (ARCH §8.3) ---- */')
    w('#define HNAP_RXQ_DEPTH_WORDS      %du' % q['depth_words'])
    w('#define HNAP_RXQ_MAGIC            0x%02Xu' % q['magic'])
    w('#define HNAP_RXQ_HEADER_WORDS     %du' % q['header_words'])
    w('#define HNAP_RXQ_PAYLOAD_WORDS(len) (((uint32_t)(len) + 3u) >> 2)')
    w('#define HNAP_RXQ_PAYLOAD_BYTE(words, i) \\')
    w('    ((uint8_t)((words)[HNAP_RXQ_HEADER_WORDS + ((i) >> 2)] >> (8u * ((i) & 3u))))')
    for wn in ('w0', 'w1', 'w2', 'w3'):
        for f in q[wn]:
            emit_field(w, 'RXQ_' + wn.upper(), f)
    for k, v in q['types'].items():
        w('#define HNAP_RXQ_TYPE_%-16s %du' % (k, v))
    for k, v in q['kinds'].items():
        w('#define HNAP_RXQ_KIND_%-16s %du' % (k, v))
    w('/* Ueberlaufmarke: W0 = 0xA5F00000 (type 15, len 0), W1 = 0, W2 = W0 des ersten verworfenen')
    w(' * Pakets, W3 = Zahl der bis dahin verworfenen Pakete */')
    q = y.get('rxq_ng')
    if q:
        w('')
        w('/* ---- RXQ-Paketformat der NG-Datenpakete (ARCH §8.3), Nutzdaten ab Wort HNAP_RXQ_NG_HEADER_WORDS ---- */')
        w('#define HNAP_RXQ_NG_MAGIC         0x%02Xu' % q['magic'])
        w('#define HNAP_RXQ_NG_HEADER_WORDS  %du' % q['header_words'])
        for wn in sorted(k for k in q if k[0] == 'w' and k[1:].isdigit()):
            for f in q[wn]:
                emit_field(w, 'RXQ_NG_' + wn.upper(), f)
    q = y.get('rxq_c')
    if q:                                   # C3.5: Pakete der Stufe C (Kopf 0xA7 mit W5)
        w('')
        w('/* ---- RXQ-Paketformat der Stufe C (ARCH §8.3): Kopf 0xA7 mit W5, Nutzdaten ab Wort HNAP_RXQ_C_HEADER_WORDS ---- */')
        w('#define HNAP_RXQ_C_MAGIC          0x%02Xu' % q['magic'])
        w('#define HNAP_RXQ_C_HEADER_WORDS   %du' % q['header_words'])
        for wn in sorted(k for k in q if k[0] == 'w' and k[1:].isdigit()):
            for f in q[wn]:
                emit_field(w, 'RXQ_C_' + wn.upper(), f)
        for f in q.get('w5_ra', []):        # W5 von Typ 12: rach_timing statt kennung
            emit_field(w, 'RXQ_C_W5_RA', f)
        for f in q.get('w5_sond', []):      # C4: W5 von Typ 9: nutzer statt kennung
            emit_field(w, 'RXQ_C_W5_SOND', f)
        for k, v in q.get('types', {}).items():
            w('#define HNAP_RXQ_C_TYPE_%-14s %du' % (k, v))
        for sect in ('verloren', 'kand', 'kennungsart'):
            for k, v in q.get(sect, {}).items():
                w('#define %-40s %du' % ('HNAP_RXQ_C_%s_%s' % (sect.upper(), k), v))
        for key in ('treffer_bytes', 'ton_bytes', 'sb_bytes', 'ra_bytes'):
            if key in q:
                w('#define %-40s %du' % ('HNAP_RXQ_C_' + key.upper(), q[key]))
        for f in q.get('treffer', []):      # je Treffer zwei Nutzworte; wort = 0 erstes, 1 zweites
            w('#define %-40s %du' % ('HNAP_RXQ_C_TREFFER_%s_WORT' % f['name'].upper(), f['wort']))
            emit_field(w, 'RXQ_C_TREFFER', f)
        for f in q.get('ton', []):          # Byte-Lage der Nutzdaten von Typ 8
            w('#define %-40s %du' % ('HNAP_RXQ_C_TON_%s_BYTE' % f['name'].upper(), f['byte']))
            w('#define %-40s %du' % ('HNAP_RXQ_C_TON_%s_BYTES' % f['name'].upper(), f['bytes']))
    w('')
    w('#endif /* HNAP_REGS_H */')
    with open(dst, 'w') as f:
        f.write('\n'.join(o) + '\n')


def emit_field(w, reg, f):
    n = 'HNAP_%s_%s' % (reg, f['name'].upper())
    mask = ((1 << f['width']) - 1) << f['lsb']
    w('#define %-40s %du' % (n + '_LSB', f['lsb']))
    w('#define %-40s %du' % (n + '_WIDTH', f['width']))
    w('#define %-40s 0x%08Xu' % (n + '_MASK', mask))


if __name__ == '__main__':
    main()
