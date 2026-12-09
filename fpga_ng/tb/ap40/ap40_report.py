#!/usr/bin/env python3
"""ap40_report.py <summary.json> <RESULT.md> - schreibt das Protokoll von AP-40 aus den Messwerten des Laufs.

Erfuellt/nicht erfuellt stammt ausschliesslich aus den Pruefungen von run_ap40.py (Liste `checks`); dieses Skript
bewertet nichts selbst, es ordnet und formatiert.
"""
import json
import os
import sys
import time

CRIT = [
    ('K1', 'PLAN Nr. 1', 'HDL-BS ↔ HDL-UE (zwei Instanzen, Rolle 0/1) über Register-Stimuli: Sync → RA → Bindung → '
     'Daten beider Richtungen für MCS 0…6 ohne CRC-Fehler bei 35 dB SNR (≥ 64 Subframes je MCS und Richtung); '
     '`rach_timing` = eingestellte Verzögerung; Timing Advance ≠ 0 geübt: nach Übernahme von TA = d trifft der UL im '
     'BS-Raster ein (Pilot-Fit-Steigung |p1| < 0,02 rad je Träger), mit TA = 0 und derselben Verzögerung nicht – '
     'weist das Vorzeichen nach'),
    ('K2', 'PLAN Nr. 2', 'Gekreuzte Rollen in **einer** Instanz über `hnap_loop`: BS-TX → UE-RX und UE-TX → BS-RX'),
    ('K3', 'PLAN Nr. 3', 'Ereignisfolge von `loop_mcs0/6` reproduziert (Sync, RACH, Assoziation in denselben Subframes '
     'wie `events.txt`)'),
    ('K4', 'PLAN Nr. 4', 'Ratenwandler in der Schleife (×8 → ÷8): gleiche Bytes; gemessene Gruppenlaufzeit steht in '
     '`LAT_LOOP`'),
    ('K5', 'PLAN Nr. 5', 'Läufe mit 128 und 390/391 Takten je Abtastwert liefern identische RXQ-Inhalte (ohne '
     'Ratenwandler; mit Ratenwandler 160 und 390/391)'),
    ('KW', 'PLAN [Stufe 1]', 'W2 (zwei `hnap_symtab`, Fensterschreiben an beide), W3 (`SYNC_THR`), Fensterdekodierung '
     'mit Antwort auf die Lücken des Adressraums, `HNAP_DBG = 0`'),
    ('K0', 'Regel 1/7', 'Vektorbestand (Prüfsummen) und HNAP-Quellbaum unverändert'),
    ('K11', 'Regel 4', 'drei Werkzeugstufen (iverilog, Verilator, xvlog) für `hnap_core`, `hnap_top` und die '
     'Testbench-Hüllen; Kompilate'),
    ('R6', 'Regel 6', 'Budget: kein FIFO-Über-/Unterlauf, keine Stufe zu spät (`ERR_STATUS.budget` = 0) in allen '
     'Läufen'),
    ('K12', 'Regel 3', 'Gegenproben: verfälschte Mitschriften/Sollwerte und RTL-Mutanten von `hnap_core`/`hnap_top` '
     'werden erkannt'),
]


def md(s):
    return str(s).replace('|', '\\|')


def main():
    S = json.load(open(sys.argv[1]))
    checks = S['checks']
    out = []
    nf = len([c for c in checks if not c[2]])
    out.append('# AP-40 – `hnap_top` und Systemschleifen – Protokoll\n')
    out.append('Erzeugt von `tb/ap40/ap40_report.py` aus dem Lauf `make -C tb/ap40 all` vom %s, Laufzeit %d s. Alle '
               'Zahlen sind in diesem Lauf gemessen (Mitschriften `tb/ap40/build/run/*.log`, Zusammenfassung '
               '`build/summary.json`); erfüllt/nicht erfüllt stammt aus den Prüfungen von `run_ap40.py`/'
               '`ap40_check.py`, nicht aus diesem Skript.\n' % (time.strftime('%Y-%m-%d %H:%M'), S['secs']))
    out.append('**Gesamtergebnis: %s** (%d Einzelprüfungen, davon %d nicht erfüllt).\n' %
               ('alle Kriterien erfüllt' if nf == 0 else 'NICHT alle Kriterien erfüllt', len(checks), nf))
    out.append('Lieferumfang: `rtl/hnap_core.v` (Kern in der clk-Domäne), `rtl/hnap_top.v` (Kern + Plattformrand: '
               'Ratenwandler, Async-FIFOs, l_clk-Logik, Messregister), `tb/common/chan_model.{h,cpp}` (Kanalmodell), '
               '`tb/ap40/{Makefile, build.sh, tb_ap40_core.v, tb_ap40_top.v, ap40_main.cpp, ap40_check.py, '
               'run_ap40.py, ap40_report.py, synth_ooc.tcl}`, Abweichungen `docs/abweichungen/ap40.md`.\n')
    out.append('## 1. Kriterien\n')
    out.append('| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen (gemessen) |')
    out.append('|---|---|---|---|---|')
    for k, src, txt in CRIT:
        cs = [c for c in checks if c[0] == k]
        ok = cs and all(c[2] for c in cs)
        det = '<br>'.join('%s **%s**: %s' % ('✔' if c[2] else '✘', md(c[1]), md(c[3])) for c in cs)
        out.append('| %s | %s | %s | %s | %s |' % (k, src, md(txt), 'erfüllt' if ok else '**nicht erfüllt**', det))
    out.append('')
    # ---- Laeufe
    runs = S.get('runs', {})
    out.append('## 2. Läufe\n')
    out.append('Kern = zwei `hnap_core` mit Kanal bei 256 kS/s (Strobe-Raster 128 fest bzw. 390/391 im Wechsel); '
               'top = `hnap_top` mit Ratenwandlern, Async-FIFOs und l_clk (160 Takte je Abtastwert: l_clk 20 MHz, '
               '390,625: l_clk 8,192 MHz, clk immer 100 MHz). sys = BS (Instanz 0, ROLE 0) gegen UE (Instanz 1, '
               'ROLE 3); xbu = gekreuzt BS-TX/UE-RX, xub = gekreuzt UE-TX/BS-RX in einer Instanz (Kern: '
               '`hnap_loop`, top: DAC -> ADC). D = Verzögerung je Richtung in Abtastwerten 256 kS/s, SNR bezogen auf '
               'ein voll belegtes Symbol (8196² I16², `chan_model`), CFO in rad je Abtastwert (DL +, UL −).\n')
    out.append('| Lauf | Modus | Szen. | MCS | D / LOOP_DELAY | CFO | SNR | Takte/Abt. | DL richtig/gesendet | '
               'UL richtig/gesendet | Subframes DL/UL | rach_timing | LAT_LOOP | max \\|p1\\| rad | Sekunden | '
               'Ergebnis |')
    out.append('|---|---|---|---:|---:|---:|---:|---:|---|---|---|---|---:|---:|---:|---|')
    for rid in sorted(runs):
        r = runs[rid]
        m = r.get('metrics', {})
        fails = [c[0] for c in r.get('checks', []) if not c[1]]
        rt = m.get('rach_timing')
        if rt is None and m.get('assoc_req'):
            rt = [x[0] for x in m['assoc_req']]
        dly = m.get('delay', m.get('loop_delay', ''))
        p1 = m.get('p1_max_rad')
        out.append('| %s | %s | %s | %s | %s | %s | %s | %s | %s/%s | %s/%s | %s/%s | %s | %s | %s | %s | %s |' % (
            rid, m.get('mode', ''), m.get('scen', ''), m.get('mcs', ''), dly, m.get('cfo', ''), m.get('snr', ''),
            m.get('cps', ''), m.get('dl_ok', ''), m.get('dl_sent', ''), m.get('ul_ok', ''), m.get('ul_sent', ''),
            m.get('dl_sf', ''), m.get('ul_sf', ''), md(rt) if rt is not None else '', m.get('lat_loop', ''),
            '%.5f' % p1 if p1 is not None else '', r.get('secs', ''),
            'ok' if (not fails and r.get('rc') == 0) else md('FEHLER rc=%s %s' % (r.get('rc'), fails[:4]))))
    out.append('')
    # ---- Mutanten
    mut = S.get('mutants') or []
    out.append('## 3. RTL-Mutanten (K12)\n')
    out.append('Je Mutant eine Änderung in einer Kopie von `rtl/` (nur `hnap_core.v` bzw. `hnap_top.v`), eigenes '
               'Kompilat und ein kurzer Lauf; „erkannt“ heißt: mindestens eine Prüfung von `ap40_check.py` schlägt '
               'fehl.\n')
    out.append('| Mutant | Änderung | erkannt | wodurch |')
    out.append('|---|---|---|---|')
    for mid, desc, det, why in mut:
        out.append('| %s | %s | %s | %s |' % (mid, md(desc), 'ja' if det else '**nein**', md(why)))
    out.append('')
    # ---- Festlegungen
    out.append('## 4. Entscheidungen und Festlegungen (Einzelheiten `docs/abweichungen/ap40.md`)\n')
    out.append('- **Aufteilung:** `hnap_core` (clk-Domäne, 256 kS/s, alle Kernmodule) und `hnap_top` (Kern + '
               'Plattformrand). Testbenches ohne Ratenwandler (Strobe-Vertrag 128) instanziieren `hnap_core`.')
    out.append('- **W1** (ROMs des Sendeformats): `hnap_core`/`hnap_top` haben je ROM einen Dateinamen-Parameter. '
               '**[Stufe 4]** Die FMT_M1-Inhalte erzeugt `tools/gen_roms.py` nach `rtl/rom/` (Datenworte bitgleich '
               'zu den früheren Dateien in `tb/apm1/rom_request/`, `tb/ap01` K12); die Testbenches benutzen die '
               'Vorgaben der Parameter (blosse Dateinamen, Arbeitsverzeichnis `rtl/rom/`).')
    out.append('- **W2** (Symboltabelle): zwei Instanzen (Sende-Instanz in `hnap_tx_top`, Empfangs-Instanz in '
               '`hnap_core`), Fenster schreibt beide, gelesen wird die Empfangs-Instanz; bei `CTRL.rst_tx = 1` kein '
               'Fensterzugriff (SLVERR). Nachweis: Lauf `kw_window_symtab`, Mutant M4.')
    out.append('- **W3** (`SYNC_THR`): Registerformat unverändert (u16.6 quadriert, ARCH §8.2); die PL rechnet '
               '`thr = floor(sqrt(v·2^26))` (u21.16), die Resetcodes 32 113/23 593 ergeben exakt die Model-Konstanten '
               '1 468 006/1 258 291. Nachweis: Lauf `kw_sync_thr`, Mutant M7.')
    out.append('- **W7** (`RATE_SHIFT`): Reset bleibt 0, die Software schreibt `0x0E0D` (wie ARCH §8.2); alle Läufe '
               'tun das.')
    out.append('- **TX-Ausgabe zum DAC nach Index** statt nach Vorfüllung 6: feste Latenz in Abtastwerten, unabhängig '
               'vom Taktverhältnis (Voraussetzung für K5 mit Ratenwandlern); TX-FIFO 32 × 32 bit.')
    out.append('- **`LAT_LOOP`** = Epoche des PL-Sync − Beginn von TX-Symbol 62 in Subframe 0 (gekreuzt BS-TX/UE-RX); '
               '`UL_OFFSET_SMP = RX_OFFSET_SMP = LAT_LOOP` für die Läufe mit zwei `hnap_top` (Wert: %s).' %
               S.get('lat_loop'))
    out.append('- **UE nicht assoziiert:** DLCTRL-Auswertung mit Nutzernummer 1 statt `UE_ID.userid` (wie '
               '`userid = −1` der Referenz).')
    out.append('- **Gekreuzt UE-TX/BS-RX:** `hnap_tx_top.epoch_valid = 1` (Sendezeitbasis ohne Epoche).')
    out.append('')
    out.append('## 5. Ressourcen (informativ, `make -C tb/ap40 synth`, kein Abnahmekriterium)\n')
    here = os.path.dirname(os.path.abspath(__file__))
    sr = os.path.join(here, 'synth_result.txt')
    uh = os.path.join(here, 'build', 'synth', 'out', 'util_hier.rpt')
    if os.path.exists(sr):
        out.append('Vivado 2022.2, `synth_design -mode out_of_context`, xc7z020clg400-1, clk 10 ns, l_clk 4 ns (beide '
                   'Domänen pauschal asynchron, nur für die Schätzung), nur Synthese, nichts platziert:\n')
        out.append('```')
        out.append(open(sr).read().strip())
        out.append('```')
    if os.path.exists(uh):
        rows = [ln for ln in open(uh) if ln.startswith('|') and ('Instance' in ln or 'hnap_' in ln or '(top)' in ln)]
        keep = []
        for ln in rows:
            name = ln.split('|')[1].strip()
            if name in ('Instance', 'hnap_top', 'u_afifo_rx', 'u_afifo_tx', 'u_rate_rx', 'u_rate_tx', 'u_core',
                        'u_dbg', 'u_ilv', 'u_regs', 'u_rx', 'u_rxq', 'u_strx', 'u_tb', 'u_tx', '(u_core)', '(hnap_top)'):
                keep.append(ln.rstrip())
        if keep:
            out.append('')
            out.append('Hierarchisch (`report_utilization -hierarchical`, Auszug; LUT = „Total LUTs“, XC7Z020: 53 200 LUT, '
                       '106 400 FF, 220 DSP, 140 RAMB36):\n')
            out.append(keep[0])
            out.append('|' + '---|' * (keep[0].count('|') - 1))
            out.extend(keep[1:])
    out.append('')
    out.append('## 6. OFFEN\n')
    for line in OFFEN:
        out.append(line)
    out.append('')
    out.append('## 7. Einzelprüfungen\n')
    out.append('```')
    for c in checks:
        out.append('%s %s %s %s' % (c[0], 'PASS' if c[2] else 'FAIL', c[1], c[3]))
    out.append('```')
    open(sys.argv[2], 'w').write('\n'.join(out) + '\n')


OFFEN = [
    '1. **Ausfallüberwachung der Zeitbasis in der Einspeisung mit angehaltener Zeit** (AP-32 OFFEN 1): der Patch '
    '`tb/ap32/patch/hnap_timebase_lost_hold.diff` ist nicht eingespielt (er ändert die Portliste eines abgenommenen '
    'Moduls, das fünf Testbenches fremder Pakete instanziieren, und `tb/ap32/run_ap32.sh` patcht selbst eine Kopie). '
    '`hnap_dbg.stall_active` bleibt offen; Stillstände über `LOST_CLKS` (4096 Takte) starten `t_abs` neu. Zu '
    'entscheiden in der Konsolidierung (Patch + `.lost_hold(1\'b0)` in tb_ap16/22/27/28 + Anpassung run_ap32.sh).',
    '2. **TRACE ohne Abgriffe:** `hnap_rx_chain` führt keine `tK_*`-Signale heraus; `hnap_trace` ist instanziiert, '
    'bekommt aber nur Nullen (FEATURES.trace = 0). Abgriffe brauchen eine Änderung von `hnap_rx_chain` (AP-28).',
    '3. **UL-Daten im gekreuzten Betrieb UE-TX/BS-RX** sind nicht möglich: ohne Empfänger in UE-Rolle gibt es kein '
    'DLCTRL, das die UL-Slots zuweist, und am UE latcht `hnap_axil_regs` `ASSIGNp` nicht. Geprüft sind dort RA, '
    '`rach_timing`, Association Request und Bindung; UL-Daten prüft K1 mit zwei Instanzen.',
    '4. **`ERR_STATUS` hat kein eigenes Bit für TX-FIFO-Überlauf** (`afifo_tx_unf` meldet Unter- und Überlauf der '
    'TX-FIFO) und keines für die Sättigung des RX-Ratenwandlers (nicht gemeldet).',
    '5. Die Vorgabewerte `UL_OFFSET_SMP`/`RX_OFFSET_SMP` gelten für die Simulation (Laufzeit der Ratenwandler und '
    'der TB-Kopplung); am Gerät bestimmt sie AP-61.',
    '6. Synthese des Gesamtentwurfs (`make -C tb/ap40 synth`, informativ) ist nur out-of-context; Board-Build, '
    'Platzierung, `report_cdc` und XDC gehören zu AP-41.',
    '7. Das optionale 18-Abgriff-Mehrwegemodell und Bruchteil-Verzögerungen sind nur informativ gefahren (kein '
    'PLAN-Kriterium).',
]

if __name__ == '__main__':
    main()
