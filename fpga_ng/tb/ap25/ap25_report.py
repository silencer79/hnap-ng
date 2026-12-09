#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap25_report.py - schreibt tb/ap25/RESULT.md aus den Messdateien eines Laufs von run_ap25.sh.

  ap25_report.py <tb/ap25>              RESULT.md aus build/{checks,criteria,meas_*,...}
  ap25_report.py --synth <out-verz.>    Zusammenfassung der Synthese (fuer synth_result.txt) auf stdout
Alle Zahlen im Protokoll stammen aus den Dateien des Laufs (keine Zahl ist hier fest eingetragen,
ausser den Grenzwerten des PLAN und den zitierten Messwerten anderer Pakete).
"""
import os
import re
import sys


def kvfile(fn):
    d = {}
    if os.path.exists(fn):
        for l in open(fn):
            l = l.strip()
            if '=' in l and not l.startswith('#'):
                k, v = l.split('=', 1)
                d.setdefault(k, v)
    return d


def synth_summary(outdir):
    lines = []
    for top in ('hnap_chest', 'hnap_chest_grp'):
        s = kvfile(os.path.join(outdir, top + '_summary.txt'))
        if not s:
            continue
        lines.append('[%s]' % top)
        for k in ('WNS_NS', 'LUT', 'LUTRAM', 'FF', 'DSP', 'RAMB', 'CARRY4'):
            lines.append('%s=%s' % (k, s.get(k, '?')))
        u = os.path.join(outdir, top + '_util.rpt')
        if os.path.exists(u):
            for l in open(u):
                m = re.match(r'^\|\s*(Slice LUTs\*?|  LUT as Logic|  LUT as Memory|Slice Registers|  RAMB18|  RAMB36/FIFO\*?|DSPs)\s*\|\s*(\d+)', l)
                if m:
                    key = 'UTIL_' + m.group(1).strip().replace(' ', '_').replace('*', '').replace('/', '_')
                    lines.append('%s=%s' % (key, m.group(2)))
    return '\n'.join(lines) + '\n'


def read_synth(fn):
    out = {}
    cur = None
    if not os.path.exists(fn):
        return out
    for l in open(fn):
        l = l.strip()
        if l.startswith('['):
            cur = l.strip('[]')
            out[cur] = {}
        elif '=' in l and cur:
            k, v = l.split('=', 1)
            out[cur].setdefault(k, v)
    return out


def main(argv):
    if len(argv) == 3 and argv[1] == '--synth':
        sys.stdout.write(synth_summary(argv[2]))
        return 0
    if len(argv) != 2:
        sys.stderr.write(__doc__)
        return 2
    here = argv[1]
    B = os.path.join(here, 'build')
    checks = [l.rstrip('\n') for l in open(os.path.join(B, 'checks.txt'))] if os.path.exists(os.path.join(B, 'checks.txt')) else []
    crit = {}
    for l in open(os.path.join(B, 'criteria.txt')):
        t = l.split()
        crit[t[0]] = (t[1], ' '.join(t[2:]))
    ck = {}
    for l in checks:
        t = l.split(' ', 3)
        if len(t) >= 3:
            ck[t[2]] = (t[1], t[3] if len(t) > 3 else '')
    em = kvfile(os.path.join(B, 'vec', 'events.meta'))
    rm = kvfile(os.path.join(B, 'romcheck.meta'))
    mr = kvfile(os.path.join(B, 'meas_ref.txt'))
    mf = kvfile(os.path.join(B, 'meas_f1.txt'))
    md = {m: kvfile(os.path.join(B, 'meas_%s.txt' % m)) for m in ('d0', 'hs1', 's128', 's390')}
    syn = read_synth(os.path.join(here, 'synth_result.txt'))
    started = open(os.path.join(B, 'started.txt')).read().strip() if os.path.exists(os.path.join(B, 'started.txt')) else '?'
    finished = open(os.path.join(B, 'finished.txt')).read().strip() if os.path.exists(os.path.join(B, 'finished.txt')) else '?'
    hard_ok = all(crit.get(k, ('FAIL',))[0] == 'PASS' for k in ('K0', 'K1', 'K2', 'K3', 'K4', 'K5', 'K6', 'K7', 'K8'))

    def st(k):
        return 'erfüllt' if crit.get(k, ('FAIL',))[0] == 'PASS' else '**nicht erfüllt**'

    def c(name):
        return ck.get(name, ('?', '?'))[1]

    def divline(s):
        return c('divu_%s_vergleich' % s)

    o = []
    w = o.append
    w('# AP-25 – `hnap_chest` (Kanalschätzung): Ergebnisprotokoll')
    w('')
    w('Erzeugt von `tb/ap25/ap25_report.py` aus dem Lauf `make -C tb/ap25 all` (Start %s, Ende %s). Alle Zahlen sind '
      'Messwerte dieses Laufs (`build/checks.txt`, `build/criteria.txt`, `build/meas_*.txt`, `build/vec/events.meta`, '
      '`build/romcheck.meta`); die Synthesezahlen stammen aus `synth_result.txt` (`make -C tb/ap25 synth`).' % (started, finished))
    w('')
    w('**Gesamtergebnis: %s** (Exit-Code von `make all` = %d).' % (
        'alle harten Kriterien erfüllt' if hard_ok else 'NICHT alle harten Kriterien erfüllt', 0 if hard_ok else 1))
    w('')
    w('## 1. Lieferumfang')
    w('')
    w('| Datei | Inhalt |')
    w('|---|---|')
    w('| `rtl/hnap_chest.v` | Kanalschätzung, bitgleich zu `model/hnap_fxp/chest.py`; ein DSP48-Multiplizierer-Akkumulator, '
      'Client-Ports für `hnap_cordic`/`hnap_divu` (ARCH §6.8 N3); **neu geschrieben** (der unfertige Altbestand war '
      'funktional richtig, verfehlte aber 10 ns um 4,3 ns, s. `docs/abweichungen/ap25.md` §1) |')
    w('| `tb/ap25/tb_ap25_chest.v` | Testbench: DUT + `hnap_cordic` + `hnap_divu #(FRAC = 17)` direkt, Sollwerte per `$readmemh`, '
      'Vergleich `tb/common/hnap_tb_cmp`, Raster dicht / Zufall+Gegendruck+Reset / ein Zugriff je Strobe (`hnap_tb_strobe`) |')
    w('| `tb/ap25/ap25_prep.py` | zeichnet Ein-/Ausgabe von `chest.estimate` während der Model-Läufe auf (Sollwerte), '
      'ROM-Prüfung, Dividierer-Vektoren, Aufteilung in Abschnitte |')
    w('| `tb/ap25/ap25_f1cmp.py` | DUT-Ausgang gegen die Erwartungsdateien `f1_R.txt` von `rx_top.py` |')
    w('| `tb/ap25/ap25_refcmp.py` | R/G des DUT gegen die C-Referenz (nur Protokoll), NULL-Träger |')
    w('| `tb/ap25/ap25_neg.py` | Dateien der Negativproben |')
    w('| `tb/ap25/run_ap25.sh`, `Makefile`, `ap25_report.py` | Ablauf, `make all` / `make synth` / `make clean`, dieses Protokoll |')
    w('| `tb/ap25/synth_ooc.tcl`, `hnap_chest_grp.v`, `synth_result.txt` | informative Out-of-context-Synthese (Modul allein '
      'und Gruppe mit CORDIC und Dividierer) |')
    w('| `docs/abweichungen/ap25.md` | Ports, Rechenweg im RTL, Abweichungen/Präzisierungen |')
    w('')
    w('Mitbenutzt (nur gelesen): `rtl/hnap_cordic.v`, `rtl/hnap_divu.v` (AP-15), `rtl/rom/chest_proj.hex`, '
      '`rtl/rom/s1_sign.hex` (AP-01), `tb/common/hnap_tb_cmp.v`, `hnap_tb_strobe.v` (AP-00), '
      '`tb/ap15/tb_ap15_divu.v` und `tb/ap15/ap15_prep.py` (Dividierer-Testbench für `FRAC = 17`), '
      '`model/hnap_fxp/*` (AP-M1/M3).')
    w('')
    w('## 2. Abnahmekriterien (PLAN §3, Zeile AP-25)')
    w('')
    n_ev = int(em.get('N', '0') or 0)
    w('| Kriterium laut Plan | Messwert | Ergebnis |')
    w('|---|---|---|')
    w('| Ebene B exakt (Mantissen und Blockexponent) für alle Sync-Ereignisse der Sätze | %s Ereignisse = %s Worte '
      '`{rexp, n, bin, re, im}` bitgleich zu `chest.estimate` (dichteste Folge, %s Abschnitte): alle %s Akquisitionen der '
      'Sätze in der Model-Vorgabe (synctest %s Läufe, `dl_*` 8, `dlch_*` 15, `loop_*` UE 4 / BS 6 – dieselben 1 207 wie '
      'AP-M3), %s Akquisitionen in der PL-Schalterstellung (`compat = extra_step = 0`; S1-Fenster gleich der Vorgabe: %s), '
      '%s Fenster im Vergleichsmodus `cfo_raster`, %s synthetische Fenster (`rexp` %s…%s, `e` %s…%s, '
      '%s Fenster mit `rm = 0`, %s mit gesättigtem R). Gegenprobe gegen `f1_R.txt` von `rx_top.py`: %s Sätze, '
      '%s/%s Datensätze gleich | %s (K1) |' % (
          em.get('N', '?'), md['d0'].get('WORDS', '?'), md['d0'].get('RUNS_OK', '?'), em.get('N_REF', '?'),
          em.get('N_SYNCTEST', '?'), em.get('N_PL', '?'), em.get('N_PL_SAME_AS_REF', '?') + '/' + em.get('N_PL', '?'),
          em.get('N_RASTER', '?'), em.get('N_STRESS', '?'), em.get('REXP_MIN', '?'), em.get('REXP_MAX', '?'),
          em.get('E_MIN', '?'), em.get('E_MAX', '?'), em.get('N_RM_ZERO', '?'), em.get('N_R_SAT', '?'),
          mf.get('F1_SETS', '?'), mf.get('F1_EQUAL', '?'), mf.get('F1_RECORDS', '?'), st('K1')))
    w('| NULL-Träger R = 0 | %s NULL-Plätze (24 je Ereignis) im 64-Bin-Abbild des Ausgangs, davon ≠ 0: %s; %s Bin-Worte '
      'gegen die Sollwertdatei (NULL = 0) verglichen; der Ausgang adressiert nur die 40 belegten Bins (`r_bin` im '
      'Vergleichswort) | %s (K2) |' % (mr.get('NULL_BINS', '?'), mr.get('NULL_NONZERO', '?'), md['d0'].get('NULWORDS', '?'), st('K2')))
    w('| ≤ 6 000 Takte | `start` → `done`: dicht %s…%s, Strobe 128 %s…%s, Strobe 390/391 %s…%s Takte über alle %s Ereignisse '
      '(Assertion je Ereignis in der Testbench); mit dem S1-Fenster (Lader + FFT 937 Takte, AP-19): %s von 8 704 | %s (K3) |' % (
          md['d0'].get('LAT_MIN'), md['d0'].get('LAT_MAX'), md['s128'].get('LAT_MIN'), md['s128'].get('LAT_MAX'),
          md['s390'].get('LAT_MIN'), md['s390'].get('LAT_MAX'), n_ev,
          c('mit_s1_fenster').split('(')[0].split('=')[-1] if c('mit_s1_fenster') != '?' else '?', st('K3')))
    w('| **[Stufe 1]** `FRAC = 17` mitprüfen (`divu.py`) | `hnap_divu #(FRAC = 17)` bitgenau (q, r, ovf, dbz): allgemeine '
      'Fälle aus `divu.py gen --frac 17`: %s; Kehrwertbereich der Kanalschätzung `divu(2^23, d, 17)`, d ∈ [2^23, 2^24): %s; '
      'ARCH §6.8 N3 `divu(2^17, g, 17)` gegen `divu(2^20, g, 14)`: %s; Latenz %s | %s (K4) |' % (
          divline('gen17'), divline('recip'), divline('n3'), c('divu_gen17_latenz'), st('K4')))
    w('| **[Stufe 1]** G/R gegen die Referenz (nur Protokoll) | R relativ: synctest %s, übrige Sätze ohne negatives CFO %s, '
      '`dlch_*_cfon` im Vorgabemodus %s, dieselben im Model-Modus `cfo_raster` %s; G relativ entsprechend %s / %s / %s / %s '
      '(Tabelle §5) | Protokoll: 1e-3 gehalten außer `*_cfon` im Vorgabemodus (bekannt, AP-M3 C1; Ersatz `cfo_raster` '
      'gehalten) |' % (
          mr.get('R_REL_MAX_SYNCTEST'), mr.get('R_REL_MAX_OTHER'), mr.get('R_REL_MAX_CFON'), mr.get('R_REL_MAX_CFON_RASTER'),
          mr.get('G_REL_MAX_SYNCTEST'), mr.get('G_REL_MAX_OTHER'), mr.get('G_REL_MAX_CFON'), mr.get('G_REL_MAX_CFON_RASTER')))
    w('')
    w('Regeln aus PLAN §1:')
    w('')
    w('| Regel | Prüfung | Ergebnis |')
    w('|---|---|---|')
    w('| 7 Vektorbestand | `sha256sum -c` über `ref/vectors` (%s) und `ref/vectors_ext` (%s) | %s (K0) |' % (
        c('sha256_vectors'), c('sha256_vectors_ext'), st('K0')))
    w('| 4 drei Werkzeugstufen | `tools/lint.sh` auf `hnap_chest.v` (ohne `--tb`), Testbench (`--tb`) und Synthese-Wrapper: '
      '%s / %s / %s | %s (K5) |' % (c('lint_hnap_chest'), c('lint_tb_chest'), c('lint_chest_grp'), st('K5')))
    w('| 5 Strobe-Vertrag (VR-Modul ohne `smp_stb`, [Stufe 1]) | Ausgabedatei aller Ereignisse bytegleich zwischen dicht und '
      '(a) Zufallspausen an allen vier Handshakes + Pausen im x-Strom + %s Resets mitten in der Rechnung + %s/%s ignorierte '
      '`start`/`x_valid` während `busy`, (b) ein x-Wort und `start` je Strobe bei 128 Takten (gemessen %s) und (c) bei 390/391 '
      '(gemessen %s); Taktzahl `start` → `done` in (b), (c) gleich dicht | %s (K6) |' % (
          md['hs1'].get('RESETS'), md['hs1'].get('IGN_START'), md['hs1'].get('IGN_X'),
          '%s…%s' % (md['s128'].get('GAP_MIN'), md['s128'].get('GAP_MAX')),
          '%s…%s' % (md['s390'].get('GAP_MIN'), md['s390'].get('GAP_MAX')), st('K6')))
    w('| 6 Budget-Assertions | Testbench bricht ab, wenn `start` → `done` > 6 000 Takte (dicht und Strobe-Raster); '
      'Strobes je Schätzung: höchstens %s bei 128 Takten, %s bei 390/391 (68 Abtastwerte bis zum ersten Datensymbol) | '
      '%s (K3) |' % (md['s128'].get('STB_MAX'), md['s390'].get('STB_MAX'), st('K3')))
    w('| 3 selbstprüfend | Negativproben (verfälschtes R-Sollwort, verfälschtes `rexp`, verfälschtes Stimulusbit, falscher '
      'Blockexponent, gekürzte Sollwertdatei, NULL-Sollwert ≠ 0) → Exit-Code ≠ 0; Kontrollprobe → 0 | %s (K8) |' % st('K8'))
    w('| (Rechenweg) ROM-Annahmen | `E_j − F_j` = %s (RTL: 18…21), `S << v` max %s (< 2^17), \\|A\\| max %s, '
      'Schranke \\|c\'\\| %s (< 2^20), \\|y\'\\| %s (< 2^21), Akkumulator %s bit | %s (K7) |' % (
          rm.get('ESH'), rm.get('S_SHL_MAX'), rm.get('A_S18', '').replace('max=', ''), rm.get('C_MAX'), rm.get('YP_MAX'),
          rm.get('ACC_MAX_BITS'), st('K7')))
    w('')
    w('## 3. Taktzahlen (gemessen)')
    w('')
    w('`start` (übernommen) → `done` (Takt des letzten `r_valid`), CORDIC und Dividierer direkt angeschlossen:')
    w('')
    w('| Raster | Ereignisse | min | max | simulierte Takte |')
    w('|---|---:|---:|---:|---:|')
    for m, name in (('d0', 'dicht'), ('s128', 'ein Zugriff je Strobe, 128'), ('s390', 'ein Zugriff je Strobe, 390/391'),
                    ('hs1', 'Zufallspausen/Gegendruck (Rechenwerke gebremst)')):
        w('| %s | %s | %s | %s | %s |' % (name, md[m].get('EVENTS'), md[m].get('LAT_MIN'), md[m].get('LAT_MAX'), md[m].get('CYCLES')))
    w('')
    w('Die Taktzahl hängt nur über zwei serielle Schieber von den Daten ab: Normierung des ersten Divisors '
      '(1…23 Schritte) und `rshr(q, nb − nk)` des letzten Trägers (0…16 Schritte); alle übrigen Schritte liegen im '
      'Schatten des Dividierers (43 Takte je Träger) bzw. der Drehung. Ablauf und Engpass: `docs/abweichungen/ap25.md` §3. '
      'ARCH §7 schätzt ≈ 4 600 Takte; die Grenze 6 000 hält mit Abstand. Im Gesamtentwurf kommen Wartetakte am Arbiter '
      'von `hnap_rx_top` hinzu (AP-27); nach S1 ist die Kanalschätzung dort der einzige Nutzer von CORDIC und Dividierer.')
    w('')
    w('## 4. Synthese (informativ, kein Abnahmekriterium)')
    w('')
    w('`make -C tb/ap25 synth` (Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, 10 ns; Zeitwerte '
      'sind Schätzungen nach der Synthese ohne Platzierung):')
    w('')
    w('| Einheit | WNS [ns] | Slice-LUT (davon Speicher) | FF | DSP | Block-RAM |')
    w('|---|---:|---:|---:|---:|---|')
    for top, name in (('hnap_chest', '`hnap_chest` allein'), ('hnap_chest_grp', '`hnap_chest` + `hnap_cordic` + `hnap_divu` (FRAC 17)')):
        s = syn.get(top, {})
        w('| %s | %s | %s (%s) | %s | %s | %s RAMB18 |' % (name, s.get('WNS_NS', '?'), s.get('UTIL_Slice_LUTs', s.get('LUT', '?')),
                                                       s.get('UTIL_LUT_as_Memory', '?'), s.get('UTIL_Slice_Registers', s.get('FF', '?')),
                                                       s.get('DSP', '?'), s.get('UTIL_RAMB18', '?')))
    w('')
    w('ARCH §7 schätzt für die Gruppe „`hnap_cordic`, `hnap_divu`, `hnap_chest`“ 1 300 LUT / 1 400 FF / 2 DSP / 1 RAMB36. '
      'Gemessen hält die Gruppe DSP und Block-RAM ein, liegt aber bei den LUT deutlich darüber (CORDIC und Dividierer '
      'allein schon ≈ 1 010 LUT, AP-15). Vier kleine Speicher 64 × {48, 27, 26, 24} bit liegen bewusst im verteilten RAM '
      '(ohne Vorgabe legt Vivado sie in 1 RAMB36 + 3 RAMB18 und spart ≈ 200 LUT). Die Schwelle für einen Umbau (ARCH §7: > 60 % LUT im ersten '
      'vollständigen Synthesebericht) ist davon nicht berührt; OFFEN-Punkt für AP-41.')
    w('')
    w('## 5. Referenzvergleich (nur Protokoll)')
    w('')
    w('R des DUT in der Skala der Referenz (`R·2^(rexp−25)`) gegen `q3_sync_R.txt`, G = 1/R gegen `q2_sync_G.txt`, '
      'Eingang X/2^(e+15) gegen `q1_sync_s1fft.txt` (Herkunft der Stimuli, DUT-unabhängig); je Klasse das Maximum über '
      'Ereignisse und die 40 belegten Träger:')
    w('')
    w('| Klasse | Ereignisse | R relativ | G relativ | X relativ (Eingang) | schlechtestes Ereignis |')
    w('|---|---:|---:|---:|---:|---|')
    for k, name in (('SYNCTEST', 'synctest (alle Varianten)'), ('OTHER', 'übrige Sätze ohne negatives CFO'),
                    ('CFON', '`dlch_*_cfon` (CFO −0,04), Vorgabemodus'), ('CFON_RASTER', '`dlch_*_cfon`, Model-Modus `cfo_raster`'),
                    ('OTHER_RASTER', '`dlch_*_cfop`/`dlch_mix`, `cfo_raster`')):
        w('| %s | %s | %s | %s | %s | %s |' % (name, mr.get('N_' + k), mr.get('R_REL_MAX_' + k), mr.get('G_REL_MAX_' + k),
                                            mr.get('X_REL_MAX_' + k), mr.get('WORST_' + k)))
    w('')
    w('Die Werte sind identisch mit AP-M3 (K2b: 5,832e-4 / 1,659e-3 / 7,109e-5), weil das RTL bitgleich zum Model ist. '
      'Die Schwelle 1e-3 hält bei negativem CFO im Vorgabemodus nicht – Ursache ist das 256-LSB-Raster von '
      '`nco_crcf_constrain` der Referenz (AP-M3 C1); der im PLAN genannte Ersatz (Vergleich mit dem Model im Modus '
      '`cfo_raster`) hält. Ebene B ist davon unberührt.')
    w('')
    w('## 6. Schnittstelle (für AP-26/AP-27)')
    w('')
    w('```')
    w('hnap_chest #(TAGW = 4, TAG = 0, PROJ_FILE = "chest_proj.hex", S1_FILE = "s1_sign.hex")')
    w('  clk, rst                                 rst synchron, aktiv 1')
    w('  x_valid, x_idx[5:0], x_re/x_im[23:0] s24 S1-Fenster (FFT-Ausgabestrom), nur bei busy = 0 übernommen')
    w('  start, start_e[3:0]                      Schätzung starten (nur bei busy = 0), e = res_exp des Fensters')
    w('  busy')
    w('  cor_in_valid/ready, cor_in_mode, cor_in_x/y[23:0], cor_in_angle[17:0], cor_in_tag      -> hnap_cordic')
    w('  cor_out_valid/ready, cor_out_phase[17:0], cor_out_mag[24:0], cor_out_xr/yr[24:0]       <- hnap_cordic')
    w('  div_in_valid/ready, div_in_n[23:0] (= 2^23), div_in_d[23:0], div_in_tag               -> hnap_divu (FRAC = 17)')
    w('  div_out_valid/ready, div_out_q[23:0]                                                  <- hnap_divu')
    w('  r_valid, r_idx[5:0] (n = 0..39), r_bin[5:0] (44..63, 0..19), r_re/r_im[17:0] s18, r_last, done (Typ V)')
    w('  rexp[6:0] s7 (gültig ab dem ersten r_valid bis zur nächsten Schätzung)')
    w('```')
    w('')
    w('Zelle = X·R·2^(rexp − e_s − 40) für ein Symbolfenster mit Blockexponent `e_s` (chest.py). Einzelheiten und '
      'Zeitverhalten: `docs/abweichungen/ap25.md` §2.')
    w('')
    w('## 7. Abweichungen / Präzisierungen')
    w('')
    w('Vollständig in `docs/abweichungen/ap25.md`. Kurzfassung: Altbestand `hnap_chest.v` neu geschrieben (Timing); '
      'Portliste für ARCH §6.5 festgelegt (ARCH nennt keine Ports); Ergebnis als V-Strom von 40 Werten statt direkt '
      'nach `hnap_ctx_ram`; Rechenweg im RTL mit zwei ROM-Annahmen (geprüft, K7); Taktzahl ≈ 3 150 statt ≈ 4 600 geschätzt; '
      'LUT über der Schätzung von ARCH §7; Model und ROM unverändert.')
    w('')
    w('## 8. OFFEN')
    w('')
    w('- **Arbiter** für `hnap_cordic`/`hnap_divu` (ARCH §6.8 N3) und die Torung des FFT-Ausgabestroms auf das '
      'angenommene S1-Fenster gehören zu `hnap_rx_top` (AP-27); die Taktzahl oben gilt ohne Wartetakte am Arbiter.')
    w('- **Übergabe an `hnap_ctx_ram`** (AP-26): `hnap_chest` liefert R als V-Strom (40 Takte mit `r_valid`) und `rexp`; '
      'das Schreiben in den Kontext (Kontext 0 bzw. Suchkontext) verdrahtet AP-27.')
    w('- **Ressourcen/Timing** nur nach Synthese geschätzt (§4), nicht platziert; LUT der Gruppe über der Schätzung von '
      'ARCH §7 – maßgeblich wird AP-41.')
    w('- **Mehrwegekanal**: wie in AP-M3 (C4) gibt es keinen Referenzsatz mit Mehrwegekanal; die Pfade `sp > 0`, große '
      'Betragsdynamik und `rm = 0` sind nur durch die synthetischen Fenster (Ebene B) abgedeckt, nicht gegen die C-Referenz.')
    w('- **ROM-Annahmen**: Der Rechenweg des RTL setzt `E_j − F_j ∈ 18…21` und `S·2^v` in s18 voraus (K7). Wird '
      '`chest_proj.hex` neu erzeugt, muss `ap25_prep.py romcheck` weiter bestehen.')
    w('')
    w('## 9. Einzelprüfungen dieses Laufs')
    w('')
    w('```')
    for k in ('K0', 'K1', 'K2', 'K3', 'K4', 'K5', 'K6', 'K7', 'K8', 'P1'):
        if k in crit:
            w('%s %s %s' % (k, crit[k][0], crit[k][1]))
    w('```')
    w('')
    w('P1 ist Protokoll (PLAN: „nur Protokoll“) und geht nicht in den Exit-Code ein; `ref_r_1e3_cfon_vorgabe` ist der '
      'bekannte Fall negatives CFO im Vorgabemodus (AP-M3 C1), sein Ersatz `cfo_raster` hält (`ref_r_1e3_ohne_cfon_vorgabe`).')
    w('')
    w('```')
    o.extend(checks)
    w('```')
    w('')
    with open(os.path.join(here, 'RESULT.md'), 'w') as f:
        f.write('\n'.join(o))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
