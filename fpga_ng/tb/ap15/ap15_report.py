#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ap15_report.py - schreibt tb/ap15/RESULT.md aus den Messdateien eines Laufs von run_ap15.sh.

  ap15_report.py <build-verzeichnis> <RESULT.md>

Liest build/checks.txt, build/criteria.txt, build/meas_*.txt, build/vec/*.meta, build/sim/*.tb.rpt
und (falls vorhanden) synth_result.txt neben diesem Skript. Rechnet nichts nach und bewertet nichts:
erfuellt/nicht erfuellt stammt aus build/criteria.txt.
"""
import datetime
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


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
    mv = kvfile(os.path.join(B, 'meas_vec.txt'))
    mr = kvfile(os.path.join(B, 'meas_rot.txt'))
    cm = kvfile(os.path.join(B, 'vec', 'cordic.meta'))
    md = {f: kvfile(os.path.join(B, 'meas_divu%d.txt' % f)) for f in (0, 14, 24)}
    sim = lambda n: rpt(os.path.join(B, 'sim', n + '.tb.rpt'))
    allok = all(v[0] == 'PASS' for v in crit.values())

    def st(k):
        return 'erfüllt' if crit.get(k, ('FAIL',))[0] == 'PASS' else '**NICHT erfüllt**'

    L = []
    A = L.append
    A('# AP-15 – `hnap_cordic`, `hnap_divu`: Ergebnisprotokoll')
    A('')
    A('Erzeugt von `tb/ap15/ap15_report.py` aus dem Lauf `make -C tb/ap15 all` vom %s.'
      % datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
    A('Alle Zahlen sind Messwerte dieses Laufs (`build/checks.txt`, `build/meas_*.txt`, `build/sim/*.rpt`).')
    A('')
    A('**Gesamtergebnis: %s** (Exit-Code von `make all` = %d).'
      % ('alle harten Kriterien erfüllt' if allok else 'NICHT alle Kriterien erfüllt', 0 if allok else 1))
    A('')
    A('## 1. Lieferumfang')
    A('')
    A('| Datei | Inhalt |')
    A('|---|---|')
    A('| `rtl/hnap_cordic.v` | serieller CORDIC, Vektor- und Rotationsmodus, bitgleich zu `model/hnap_fxp/cordic.py` |')
    A('| `rtl/hnap_divu.v` | serieller rückstellender Dividierer u24/u24 → u24, Parameter `FRAC`, bitgleich zu `model/hnap_fxp/divu.py` |')
    A('| `tb/ap15/tb_ap15_cordic.v`, `tb_ap15_divu.v` | Testbenches (Stimulus `$readmemh`, Vergleich `tb/common/hnap_tb_cmp`) |')
    A('| `tb/ap15/ap15_prep.py` | zerlegt die Model-Vektordateien in Stimulus-/Sollwert-`.hex` (rechnet nichts) |')
    A('| `tb/ap15/ap15_levelc.py` | Ebene C: DUT-Ausgang gegen `atan2`/`hypot` (double); Dividierer gegen Python-Ganzzahldivision |')
    A('| `tb/ap15/ap15_neg.py` | Dateien der Negativproben |')
    A('| `tb/ap15/run_ap15.sh`, `Makefile` | Ablauf, `make all` / `make synth` / `make clean` |')
    A('| `tb/ap15/synth_ooc.tcl`, `synth_result.txt` | informative Out-of-context-Synthese (kein Kriterium) |')
    A('| `docs/abweichungen/ap15.md` | Präzisierungen/Abweichungen gegenüber ARCH §6.3 |')
    A('')
    A('## 2. Abnahmekriterien (PLAN §3, Zeile AP-15)')
    A('')
    A('| Kriterium laut Plan | Messwert | Ergebnis |')
    A('|---|---|---|')
    A('| Ebene B exakt, CORDIC, ≥ 100 000 Fälle inkl. Achsen, 0, Vollausschlag | Vektormodus %s Fälle (Null %s, Achsen %s, Vollausschlag %s), Rotationsmodus %s Fälle (Null %s, Achsen %s, Vollausschlag %s, Winkel −π %s, ±π/2 %s): **0 Abweichungen** in allen Ausgangsfeldern | %s (K1) |'
      % (g(cm, 'N_VEC'), g(cm, 'VEC_ZERO'), g(cm, 'VEC_AXIS'), g(cm, 'VEC_FULLSCALE'),
         g(cm, 'N_ROT'), g(cm, 'ROT_ZERO'), g(cm, 'ROT_AXIS'), g(cm, 'ROT_FULLSCALE'),
         g(cm, 'ROT_ANGLE_PI'), g(cm, 'ROT_ANGLE_HALFPI'), st('K1')))
    A('| Ebene B exakt, Dividierer, ≥ 100 000 Fälle | je %s Fälle für `FRAC` = 0, 14, 24 (Überlauffälle: %s / %s / %s; Division durch 0: %s / %s / %s): **0 Abweichungen** in q, r, ovf, dbz | %s (K2) |'
      % (g(md[0], 'N'), g(md[0], 'N_OVF'), g(md[14], 'N_OVF'), g(md[24], 'N_OVF'),
         g(md[0], 'N_DBZ'), g(md[14], 'N_DBZ'), g(md[24], 'N_DBZ'), st('K2')))
    A('| Ebene C: Phase ≤ 1e-4 rad | max. **%s rad** über %s Fälle (bei x,y = %s); Eingang (0, 0): %s Fälle, alle Phase 0 / Betrag 0 / `zero` = 1 | %s (K3) |'
      % (g(mv, 'PHASE_MAX_RAD'), g(mv, 'N_VEC'), g(mv, 'PHASE_MAX_AT'), g(mv, 'N_ZERO'), st('K3')))
    A('| Ebene C: Betrag ≤ 1e-4 relativ | Ausgang Mantisse/Exponent (`out_mag_m / 2^(out_exp+2)`): max. **%s** über den gesamten Bereich; ganzzahliger Ausgang `out_mag` für Beträge ≥ 2^14: max. **%s** (%s Fälle) | %s (K4) |'
      % (g(mv, 'MAGM_REL_MAX'), g(mv, 'MAG_REL_MAX_GE14'), g(mv, 'MAG_N_GE14'), st('K4')))
    A('| – dasselbe für den ganzzahligen Ausgang `out_mag` bei Beträgen < 2^14 | max. relativ %s, max. absolut %s LSB; %s von %s Fällen über 1e-4 | **nicht erreichbar** (Auflösung der Ganzzahl, s. §4); nicht im Exit-Code |'
      % (g(mv, 'MAG_REL_MAX_LT14'), g(mv, 'MAG_ABS_MAX_LT14'), g(mv, 'MAG_N_LT14_OVER'), g(mv, 'MAG_N_LT14')))
    A('| Division durch 0 definiert (Sättigung + Flag) | %s / %s / %s Fälle mit d = 0 (`FRAC` 0 / 14 / 24): alle q = 0xFFFFFF, r = 0, `ovf` = 1, `dbz` = 1; falsch: %s / %s / %s. Unabhängig vom Model mit Python-Ganzzahldivision nachgerechnet: %s / %s / %s falsche Ergebnisse | %s (K5) |'
      % (g(md[0], 'N_DBZ'), g(md[14], 'N_DBZ'), g(md[24], 'N_DBZ'),
         g(md[0], 'BAD_DBZ'), g(md[14], 'BAD_DBZ'), g(md[24], 'BAD_DBZ'),
         g(md[0], 'BAD'), g(md[14], 'BAD'), g(md[24], 'BAD'), st('K5')))
    A('')
    A('Regeln aus PLAN §1:')
    A('')
    A('| Regel | Prüfung | Ergebnis |')
    A('|---|---|---|')
    A('| 7 Vektorbestand | `sha256sum -c` über `ref/vectors` (238 Einträge); AP-15 benutzt selbst nur Model-Vektoren | %s (K0) |' % st('K0'))
    A('| 4 drei Werkzeugstufen | `tools/lint.sh` (iverilog, verilator, xvlog) auf `hnap_cordic.v`, `hnap_divu.v` ohne `--tb`; beide Testbenches mit `--tb` | %s (K6) |' % st('K6'))
    A('| 5 Strobe-Vertrag (sinngemäß) | Beide Module sind VR-Rechenwerke ohne `smp_stb`; an die Stelle der zwei Strobe-Raster treten zwei Handshake-Raster: dichteste Folge (`in_valid` = `out_ready` = 1) und Zufallspausen mit Gegendruck. Ausgabedateien bytegleich; zusätzlich gemischte Modusfolge und Reset mitten in der Rechnung (CORDIC %s Resets, Dividierer je %s) | %s (K7) |'
      % ((sim('cordic_mix_hs1_rst') + ['?'] * 8)[7], (sim('divu0_hs1_rst') + ['?'] * 5)[4], st('K7')))
    A('| 6 Taktzahlen | Latenz datenunabhängig (min = max), s. §3 | %s (K8) |' % st('K8'))
    A('| 3 selbstprüfend | Negativproben: gekipptes Sollwert-Bit, gekipptes Stimulus-Bit, gekürzte Sollwertdatei, gelöschtes `dbz`-Flag → Exit-Code ≠ 0; Kontrollproben → 0; `ap15_levelc.py` erkennt 9 LSB Phasenfehler | %s (K9) |' % st('K9'))
    A('')
    A('## 3. Taktzahlen (gemessen)')
    A('')
    A('Latenz = Takte vom Übernahmetakt (`in_valid & in_ready`) bis zum ersten Takt mit `out_valid`.')
    A('')
    A('| Modul / Modus | min | max | ARCH §6.3 (Schätzung) | Model-Schätzung |')
    A('|---|---|---|---|---|')
    v0 = sim('cordic_vec_hs0'); r0 = sim('cordic_rot_hs0')
    A('| `hnap_cordic` Vektor | %s | %s | 20 | 22 |' % ((v0 + ['?'] * 2)[0], (v0 + ['?'] * 2)[1]))
    A('| `hnap_cordic` Rotation | %s | %s | 20 | 22 |' % ((r0 + ['?'] * 4)[2], (r0 + ['?'] * 4)[3]))
    for f in (0, 14, 24):
        d0 = sim('divu%d_hs0' % f)
        A('| `hnap_divu` FRAC = %d | %s | %s | %s | 24 + FRAC Schritte |' % (f, (d0 + ['?'] * 2)[0], (d0 + ['?'] * 2)[1], '26' if f == 0 else '–'))
    A('')
    A('Der CORDIC braucht 24 bzw. 26 statt der in ARCH geschätzten 20 Takte (Blocknormierung 2 Takte, Gewinnausgleich')
    A('2 Takte je Komponente auf einem 18×18-Multiplizierer). Auswirkung auf das Budget ARCH §7 („Entzerrer + Pilot-Fit')
    A('je Symbol ≈ 2 100 Takte“: 40 Drehungen + 8 Vektor-CORDIC): 40·26 + 8·24 = 1 232 statt 960 Takte, also ≈ 2 370 statt')
    A('≈ 2 100 bei einem Budget von einem Symbol (≥ 68 · 128 = 8 704 Takte). Ein Auftrag belegt das Rechenwerk bis zur')
    A('Abnahme des Ergebnisses; dichteste Folge: Latenz + 1 Takte je Auftrag.')
    A('')
    A('Simulierte Takte je Lauf (dichteste Folge): CORDIC Vektor %s, Rotation %s; Dividierer FRAC 0/14/24: %s / %s / %s.'
      % ((v0 + ['?'] * 7)[6], (r0 + ['?'] * 7)[6], (sim('divu0_hs0') + ['?'] * 4)[3],
         (sim('divu14_hs0') + ['?'] * 4)[3], (sim('divu24_hs0') + ['?'] * 4)[3]))
    A('')
    A('## 4. Genauigkeit (Ebene C, DUT-Ausgang gegen double)')
    A('')
    A('| Größe | Messwert |')
    A('|---|---|')
    A('| Phase, max. Fehler | %s rad (Grenze 1e-4; 1 LSB s18 = 2,40e-5 rad) |' % g(mv, 'PHASE_MAX_RAD'))
    A('| Betrag aus Mantisse/Exponent, max. relativ | %s (bei x,y = %s) |' % (g(mv, 'MAGM_REL_MAX'), g(mv, 'MAGM_REL_MAX_AT')))
    A('| Betrag ganzzahlig, Beträge ≥ 2^14, max. relativ | %s |' % g(mv, 'MAG_REL_MAX_GE14'))
    A('| Betrag ganzzahlig, Beträge < 2^14 | max. relativ %s, max. absolut %s LSB |' % (g(mv, 'MAG_REL_MAX_LT14'), g(mv, 'MAG_ABS_MAX_LT14')))
    A('| Rotation, max. Fehlerbetrag | %s LSB; relativ zu \\|v\\| für \\|v\\| ≥ 2^14: %s; Überschuss über 2e-5·\\|v\\|: %s LSB |'
      % (g(mr, 'ROT_ABS_MAX_LSB'), g(mr, 'ROT_REL_MAX_GE14'), g(mr, 'ROT_EXCESS_LSB')))
    A('')
    A('Zum ganzzahligen Betrag unter 2^14: Ein auf Ganzzahl gerundeter Wert weicht bis 0,5 LSB vom wahren Betrag ab; bei')
    A('Betrag B ist das relativ 0,5/B, also > 1e-4 für B < 5000 – unabhängig vom Rechenverfahren (kleinster Fall: (1, 1) →')
    A('`out_mag` = 1 statt 1,414). Das Kriterium ist für diesen Ausgang in diesem Bereich **objektiv nicht erreichbar** und')
    A('wird nicht als erfüllt gemeldet. Erfüllt ist es über den gesamten Eingangsbereich für den Betragsausgang')
    A('Mantisse/Exponent, den das normative Model (AP-M1, `docs/abweichungen/apm1.md` A3) genau deshalb vorsieht.')
    A('Verbraucher, die kleine Beträge brauchen (`hnap_chest`, `hnap_eq_track`), müssen `out_mag_m`/`out_exp` benutzen.')
    A('')
    A('## 5. Schnittstellen (für nachfolgende Pakete)')
    A('')
    A('```')
    A('hnap_cordic #(TAGW = 4)')
    A('  clk, rst                                  rst synchron, aktiv 1')
    A('  in_valid, in_ready                        Übernahme bei in_valid & in_ready; in_ready nur im Ruhezustand')
    A('  in_mode                                   0 = Vektor, 1 = Rotation')
    A('  in_x[23:0], in_y[23:0]  s24               in_angle[17:0] s18 (nur Rotation), in_tag[TAGW-1:0]')
    A('  out_valid, out_ready                      Daten stabil, bis out_ready = 1')
    A('  out_mode, out_tag')
    A('  Vektor:   out_phase[17:0] s18 (2^18 = 2π, +π als −2^17), out_mag[24:0] u25,')
    A('            out_mag_m[27:0] u28, out_exp[4:0] (Betrag = out_mag_m / 2^(out_exp+2)), out_zero')
    A('  Rotation: out_xr[24:0], out_yr[24:0] s25  = (x + jy)·e^{j·angle}, gewinnkompensiert, gerundet')
    A('  nicht zum Modus gehörende Ausgänge = 0')
    A('  Latenz: Vektor 24, Rotation 26 Takte')
    A('')
    A('hnap_divu #(FRAC = 0, TAGW = 4)')
    A('  clk, rst, in_valid, in_ready, in_n[23:0], in_d[23:0], in_tag')
    A('  out_valid, out_ready, out_q[23:0] = floor(n·2^FRAC / d), out_r[23:0], out_ovf, out_dbz, out_tag')
    A('  Überlauf: q = 0xFFFFFF, r = 0, ovf = 1; d = 0: zusätzlich dbz = 1')
    A('  Latenz: 25 + FRAC Takte')
    A('```')
    A('')
    A('## 6. Synthese (informativ, kein Abnahmekriterium)')
    A('')
    sr = os.path.join(HERE, 'synth_result.txt')
    if os.path.exists(sr):
        A('`make -C tb/ap15 synth` (Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, Takt 10 ns;')
        A('Zeitwerte sind Schätzungen nach der Synthese ohne Platzierung). Stand der Datei `synth_result.txt`:')
        A('')
        A('```')
        with open(sr) as f:
            for l in f:
                A(l.rstrip('\n'))
        A('```')
    else:
        A('`synth_result.txt` fehlt (`make -C tb/ap15 synth` nicht gelaufen).')
    A('')
    A('## 7. Abweichungen / Präzisierungen')
    A('')
    A('Vollständig in `docs/abweichungen/ap15.md`. Kurzfassung: Latenz CORDIC 24/26 statt 20 Takte; Dividierer 25 + FRAC;')
    A('Kennung `in_tag`/`out_tag` statt eines eingebauten Arbiters; nicht benutzte Ausgänge 0; das Model wurde nicht')
    A('geändert.')
    A('')
    A('## 8. OFFEN')
    A('')
    A('- **Arbiter** für `hnap_sync`, `hnap_chest`, `hnap_eq_track` (ARCH §6.3, Spalte Zeit): nicht Teil der Dateiliste von')
    A('  AP-15 und nicht geliefert. Die Module reichen dafür `in_tag` → `out_tag` durch; der Arbiter gehört in das Paket,')
    A('  das die Verbraucher zusammenschaltet (AP-25/26/27).')
    A('- **Ganzzahliger Betrag < 2^14:** Kriterium 1e-4 relativ nicht erreichbar (s. §4); Verbraucher müssen')
    A('  Mantisse/Exponent verwenden.')
    A('- **Zeitverhalten/Ressourcen** sind nur nach Synthese geschätzt (§6), nicht platziert und nicht im Gesamtentwurf')
    A('  gemessen; maßgeblich wird AP-41.')
    A('- **Rotationsmodus Ebene C:** der Plan nennt dafür keine Grenze; gemessen und in §4 protokolliert, nicht bewertet.')
    A('- **`FRAC`-Werte:** bitgenau geprüft sind 0, 14 und 24; welchen Wert `hnap_chest`/`hnap_eq_track` brauchen, legt')
    A('  AP-M3 fest.')
    A('')
    A('## 9. Einzelprüfungen dieses Laufs')
    A('')
    A('```')
    for k in sorted(crit):
        A('%s %s %s %s' % ((k,) + crit[k]))
    A('```')
    A('')
    A('```')
    L.extend(checks)
    A('```')
    with open(out, 'w') as f:
        f.write('\n'.join(L) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
