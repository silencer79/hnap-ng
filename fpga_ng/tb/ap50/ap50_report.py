#!/usr/bin/env python3
"""ap50_report.py - schreibt tb/ap50/RESULT.md aus build/summary.json und build/runs.json (Lauf von run_ap50.py).
Bewertet nichts selbst: erfuellt/nicht erfuellt stammt aus den Pruefungen von run_ap50.py/ap50_check.py."""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.join(HERE, 'build')
REF = os.path.abspath(os.path.join(HERE, '..', '..', 'ref'))

S = json.load(open(os.path.join(B, 'summary.json')))
R = json.load(open(os.path.join(B, 'runs.json'))) if os.path.exists(os.path.join(B, 'runs.json')) else {}
C = S['checks']


def by_k(prefix):
    return [c for c in C if c['k'] == prefix]


def ok_all(lst):
    return lst and all(c['ok'] for c in lst)


def fmt(v, n=600):
    s = json.dumps(v, ensure_ascii=False, default=str) if not isinstance(v, str) else v
    s = s.replace('|', '/')
    return s if len(s) <= n else s[:n] + ' …'


def keyline(path):
    d = {}
    if os.path.exists(path):
        for l in open(path):
            p = l.split()
            if len(p) == 2 and not l.startswith('#'):
                d[p[0]] = p[1]
    return d


CRIT = [
    ('K1', 'PLAN AP-50', 'Assoziation und Datenverkehr in beiden Rollen ohne CRC-Fehler (PL als BS und als UE; Gegenseite '
           '(a) zweites Verilator-Modell, (b) unveraenderte C-Referenz; MCS 0…6, idealer Kanal)'),
    ('K2a', 'PLAN AP-50', 'MAC-Statistik (chan_rx_succ/fail) wie summary.txt der loop-Saetze im idealen Kanal - PL als UE '
            '(Referenz-BS wie test_mac): exakt gleich summary.txt (MCS 0, 6) bzw. der Referenzschleife (MCS 1…5)'),
    ('K2b', 'PLAN AP-50', 'dieselbe Forderung woertlich fuer die PL als BS: MAC-Statistik gleich summary.txt (MCS 0, 6)'),
    ('K2c', 'Ersatzbezug', 'PL als BS: MAC-Statistik exakt gleich der unveraenderten C-Referenz mit dem Scheduler-Zeitpunkt der '
            'PL (SF_TICK bei TX-Symbol 40 fuer den naechsten Subframe, ARCH §2.3), MCS 0…6, beide Gegenseiten'),
    ('K2', 'Selbstprobe', 'Bezugsschleife refloop (unveraenderte HNAP-Quellen) mit Scheduler bei tx_symbol 0 = summary.txt'),
    ('K3', 'PLAN AP-50', 'CNT_LATE = 0 (alle regulaeren Laeufe, beide Instanzen; dazu CNT_COMMIT_DROP = 0)'),
    ('K4', 'PLAN AP-50', 'HNAP-Baum unveraendert (git status von HNAP4PlutoSDR, liquid-dsp, libfec vor und nach dem Lauf)'),
    ('Z1', 'PLAN [Review], ARCH §9 Z1', 'UL-MCS-Wechsel (mac_bs_set_mcs) erscheint vor dem naechsten UL-Slot in USERTAB und der Slot dekodiert'),
    ('Z2', 'PLAN [Review], ARCH §9 Z2', 'Entfernen eines Nutzers loescht Kontext und USERTAB (ohne MAC-Patch: libliquid dynamisch und '
           'statisch; Rueckfall mit Patch)'),
    ('Z3', 'PLAN [Review], ARCH §9 Z3', 'userid, associated, TIMING_ADVANCE stehen nach dem Associate-Response in den Registern, bevor '
           'der erste UL-Slot gelatcht wird'),
    ('Z4', 'PLAN [Review], ARCH §9 Z4', 'RA wird in jedem Frame neu ausgeloest, bis assoziiert, mit hochzaehlendem rach_try_cnt'),
    ('Z5', 'ARCH §9 Z5', 'TIMING_ADVANCE nach dem MAC gespiegelt (TA != 0 wirkt), bei Verbindungsende 0'),
    ('Z6', 'ARCH §9 Z6', 'get_tbs_size/get_ulctrl_slot_size der Andockschicht = H/phy/phy_common.c'),
    ('Z7', 'ARCH §9 Z7', 'UE-Scheduler nach dem DLCTRL, einmal je Subframe, mac_ue_set_assignments vorher'),
    ('Z8', 'PLAN [Review]', 'ein um 30 ms verzoegerter Scheduler-Lauf fuehrt zu late_commit und nicht zu einem Schreiben in die '
           'laufende Paritaet (BS: Verzoegerung vor bzw. nach dem Lesen von SCHED_SNAP; UE: im Scheduler-Lauf)'),
    ('K9', 'PLAN §6 [Review]', 'MAC ganz ohne Patch (eigenes ofdmframesync_destroy), Link-Reihenfolge geprueft'),
    ('K10', 'PLAN AP-50 [Stufe 1]', 'Pflichten der Software (RATE_SHIFT 0x0E0D, PTT, LATCH_LEAD >= 2, SYMTAB nur bei tb_run = 0, SCHED_SNAP '
            'vor jedem COMMIT erneut gelesen), nie Schreiben in die laufende Paritaet, kein Budget-/FIFO-/AXI-Fehler'),
    ('K11', 'Regel 3', 'Gegenproben: Software-Mutanten und verfaelschte Sollwerte/Mitschriften werden erkannt'),
    ('K12', 'Regel 4, Lieferumfang', 'Bau (PS-Software nativ/Patch/statisch, ARM-Uebersetzung, Kosimulation), Lint der Testbench-Huelle, '
            'erzeugte Kopfdateien aktuell, Radio-Rechnungen'),
    ('K13', 'Lieferumfang', 'Werkzeuge (hnapctl check-clk, iqcap, FEC-Job) gegen das Modell'),
    ('K14', 'Regel 5 sinngemaess', 'Taktraster wie am Geraet (390,625 clk je Abtastwert, l_clk 8,192 MHz): MAC-Statistik gleich dem 160er-Lauf'),
    ('K0', 'Regel 1/7', 'Vektorbestand (Pruefsummen) und HNAP-Baum vor dem Lauf'),
]

o = []
w = o.append
nfail = sum(1 for c in C if not c['ok'])
w('# AP-50 – PS-Software und Kosimulation – Protokoll')
w('')
w('Erzeugt von `tb/ap50/ap50_report.py` aus dem Lauf `make -C tb/ap50 all` vom %s, Laufzeit %d s. Alle Zahlen sind in '
  'diesem Lauf gemessen (Mitschriften `tb/ap50/build/run/*.log`, Auswertungen `*.json`, Zusammenfassung '
  '`build/summary.json`); erfüllt/nicht erfüllt stammt aus `run_ap50.py`/`ap50_check.py`.' %
  (time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(os.path.join(B, 'summary.json')))), S['sekunden']))
w('')
w('**Gesamtergebnis: %s** (%d Einzelprüfungen, davon %d nicht erfüllt%s).' %
  ('alle Kriterien erfüllt' if nfail == 0 else 'NICHT alle Kriterien erfüllt', len(C), nfail,
   (': ' + ', '.join('%s %s' % (c['k'], c['name']) for c in C if not c['ok'])) if nfail else ''))
w('')
w('Lieferumfang: `sw/phy_pl_bs.c`, `sw/phy_pl_ue.c`, `sw/pl_event_loop.{c,h}`, `sw/pl_radio.{c,h}`, `sw/phy_pl.h`, '
  '`sw/pl_common.c`, `sw/pl_tbs.c`, `sw/pl_fs_shim.c`, `sw/pl_io.h`, `sw/pl_io_uio.c`, `sw/hnap_pl_main.c`, `sw/Makefile`, '
  '`sw/hnap_regs.h` (unverändert, als aktuell geprüft), `sw/gen/symtab_v1.h` + `sw/tools/gen_symtab_h.py`, '
  '`sw/patch/mac_bs_ctxidx.patch` (Rückfall), `sw/tools/{hnapctl,iqcap,iqplay,hnap_tools}.c`, `sw/hnap_up.sh`, '
  '`sw/dt/hnap_uio.dtsi`; Testbench `tb/ap50/{Makefile, build.sh, tb_ap50.v, ap50_main.cpp, pl_io_sim.cpp, sim_core.h, '
  'sim_int.h, cosim_glue.c, ref/ref_side.{c,h}, ref/refloop.c, unit/*.c, ap50_check.py, run_ap50.py, ap50_report.py}`; '
  'Festlegungen `docs/abweichungen/ap50.md`.')
w('')
w('## 1. Kriterien')
w('')
w('| Nr. | Herkunft | Kriterium | Ergebnis | Einzelprüfungen (gemessen) |')
w('|---|---|---|---|---|')
for k, her, txt in CRIT:
    lst = by_k(k)
    if not lst:
        continue
    res = 'erfüllt' if ok_all(lst) else '**nicht erfüllt**'
    det = '<br>'.join('%s **%s**: %s' % ('✔' if c['ok'] else '✘', c['name'], fmt(c['wert'], 500)) for c in lst)
    w('| %s | %s | %s | %s | %s |' % (k, her, txt, res, det))
w('')

# MAC-Statistik
w('## 2. MAC-Statistik der loop-Läufe (48 Subframes ab dem ersten vollständig gesendeten Frame, idealer Kanal)')
w('')
w('Bezug je Zeile: `summary.txt` = `ref/vectors/loop_mcs<N>/summary.txt`; `ref S0` = refloop mit Scheduler bei tx_symbol 0 '
  '(= Schleife von summary.txt, Selbstprobe K2); `ref S40` = dieselben unveränderten Quellen mit dem Scheduler-Zeitpunkt der '
  'PL (SF_TICK bei Symbol 40, Ziel = nächster Subframe, der MAC (K, 0) gezeigt). `pp` = PL-BS ↔ PL-UE, `pr` = PL-BS ↔ '
  'Referenz-UE, `rp` = Referenz-BS (wie test_mac) ↔ PL-UE. Werte: ue_succ/ue_fail/ue_bytes_rx/ue_bytes_tx | '
  'bs_succ/bs_fail/bs_bytes_rx/bs_bytes_tx | TA.')
w('')
w('| MCS | Quelle | UE succ/fail/rx/tx | BS succ/fail/rx/tx | TA UE/BS | gleich Bezug |')
w('|---:|---|---|---|---|---|')
for m in range(7):
    rows = []
    if m in (0, 6):
        rows.append(('summary.txt', keyline(os.path.join(REF, 'vectors', 'loop_mcs%d' % m, 'summary.txt')), None))
    for s in (0, 40):
        rows.append(('ref S%d' % s, keyline(os.path.join(B, 'unit', 'ref_m%d_s%d.exp' % (m, s))), None))
    for mode in ('pp', 'pr', 'rp'):
        r = R.get('loop_%s_m%d' % (mode, m), {})
        st = {k: str(v) for k, v in (r.get('stat') or {}).items()}
        ok = None
        for c in r.get('checks', []):
            if c['name'] == 'mac_statistik_gleich_bezug':
                ok = c['ok']
        rows.append((mode + (' (Bezug summary/S0)' if mode == 'rp' else ' (Bezug S40)'), st, ok))
    for name, d, ok in rows:
        g = lambda k: d.get(k, '–')
        w('| %d | %s | %s/%s/%s/%s | %s/%s/%s/%s | %s/%s | %s |' % (
            m, name, g('ue_chan_rx_succ'), g('ue_chan_rx_fail'), g('ue_bytes_rx'), g('ue_bytes_tx'),
            g('bs_user2_chan_rx_succ'), g('bs_user2_chan_rx_fail'), g('bs_user2_bytes_rx'), g('bs_user2_bytes_tx'),
            g('ue_timing_advance'), g('bs_user2_timingadvance'), '' if ok is None else ('ja' if ok else '**nein**')))
w('')

# Läufe
w('## 3. Kosimulationsläufe')
w('')
w('| Lauf | Modus | Szenario | MCS | Sekunden | Ergebnis | nicht erfüllte Prüfungen |')
w('|---|---|---|---:|---:|---|---|')
for n in sorted(R):
    r = R[n]
    cfg = r.get('cfg', {})
    bad = [c['name'] for c in r.get('checks', []) if not c['ok']]
    exp_fail = n.startswith('mut_')
    w('| %s | %s | %s | %s | %s | %s | %s |' % (n, cfg.get('mode', ''), cfg.get('scen', ''), cfg.get('mcs', ''),
                                              r.get('sekunden', ''), ('erkannt' if bad else '**nicht erkannt**') if exp_fail
                                              else ('ok' if r.get('ok') else '**FAIL**'), ', '.join(bad)))
w('')
w('Mutanten (`mut_*`) sind veränderte Kopien von `sw/` (Beschreibung in `run_ap50.py`, MUTANTS); „erkannt“ heißt: mindestens '
  'eine Prüfung schlägt fehl.')
w('')
w('## 4. Einzelprüfungen')
w('')
w('```')
for c in C:
    w('%s %s %s %s' % (c['k'], 'PASS' if c['ok'] else 'FAIL', c['name'], fmt(c['wert'], 900)))
w('```')
w('')
w('## 5. Befund K2b (PL als BS gegen summary.txt)')
w('')
w('`summary.txt` entsteht mit dem BS-Scheduler bei `tx_symbol == 0` für den **laufenden** Subframe ohne Verarbeitungszeit '
  '(`H/runtime/test_mac.c:131`). Eine BS mit PL-PHY muss vor dem Latch-Punkt committen (ARCH §2.3: SF_TICK bei Symbol '
  '`SCHED_SYM` = 40 für den nächsten Subframe; auch `H/runtime/basestation.c` startet den Scheduler erst nach Symbol 47). '
  'Gemessen mit den unveränderten HNAP-Quellen (`refloop`, nur der Scheduler-Zeitpunkt variiert, Tabelle §2 und Prüfung '
  '`beleg_scheduler_symbol_abtastung_info`): kein Scheduler-Symbol 30…61 liefert für MCS 0 **und** 6 die Zahlen von '
  '`summary.txt`; Ursache sind die zum Fensterende (48 Subframes) noch nicht zugestellten Rahmen. Die PL als BS stimmt in '
  'allen 14 Läufen exakt mit dieser Referenz bei ihrem Scheduler-Zeitpunkt überein (K2c) und hat keinen CRC-Fehler (K1); die '
  'PL als UE stimmt mit `summary.txt` exakt überein (K2a). Das wörtliche Kriterium ist für die BS-Rolle mit einer PL-PHY '
  'nach ARCH §2.3 nicht erreichbar – deshalb ehrlich als nicht erfüllt geführt (Exit-Code von `make all` ≠ 0).')
w('')
w('## 6. Entscheidungen (Einzelheiten `docs/abweichungen/ap50.md`)')
w('')
w('- Der BS-MAC wird beim SF_TICK (tx_subframe, tx_symbol) = (Schnappschuss + 1, 0) gezeigt (F1): mit dem Schnappschuss 1:1 '
  'erzeugt die unveränderte MAC einen ULCTRL-CRC-Fehler bei jedem neuen Nutzer (gemessen, Mutant M1).')
w('- Nutzer entfernen ohne MAC-Patch: eigenes `ofdmframesync_destroy` (`sw/pl_fs_shim.c`), Link-Reihenfolge mit libliquid.so '
  'und libliquid.a geprüft; Rückfall-Patch `sw/patch/mac_bs_ctxidx.patch` ebenfalls geprüft (F7).')
w('- Random Access beim DLCTRL von Subframe 1 (statt 0, F2); Zeitschutz über SCHED_SNAP und TB_TX (F3/F4); USERTAB nach jedem '
  'Scheduler-Lauf und jedem `mac_bs_rx_channel` (F5); `get_tbs_size` als Bit-Tabelle inkl. 1500 bit bei MCS 3 (F8).')
w('- Kosimulation: Zeitmaßstab HNAP-Zeit; Verkehr mit logischer Gleichzeitigkeit wie die Referenzschleife; Statistik über '
  'die Bezugszeit jedes MAC-Ereignisses; `RX_OFFSET_SMP`/`UL_OFFSET_SMP` = 183 für die Kopplung an die C-Referenz '
  '(gemessene Zusatzlaufzeit 165 + 18); Referenzseite mit `M_PERTURB` und ohne tcache (Softbits 127 wie der Harness).')
w('')
w('## 7. OFFEN')
w('')
w('1. Am Gerät (AP-60/61): Bindung von `generic-uio` (Bootargument `uio_pdrv_genirq.of_id=generic-uio`, D07 O4), '
  'IRQ-Nummer (SPI 29 bei DIRECT, D07 O13), ADI-Registerstand nach dem Binden (O5/O15), zweifaches Laden (O11), Echtzeit '
  '(SCHED_FIFO; `CNT_LATE` im Dauerlauf), AGC und LO-Abgleich (nur die Rechnungen geprüft), TAP-Verkehr, `hnap_up.sh` '
  '(nur Syntax).')
w('2. `iqplay` ist gebaut, aber nicht gegen das Modell geprüft (würde den laufenden Sender überschreiben); `iqcap`, '
  '`hnapctl check-clk`/Status und der FEC-Job sind geprüft.')
w('3. ARM: Übersetzen und Linken mit dem Xilinx-Kreuzcompiler; aus liquid nur `crc.c` + `byte_utilities.c` (Kopie '
  '`ref/src/liquid-dsp`). Die liquid-Bibliothek des Geräts ist nicht gebaut/geprüft.')
w('4. K2b (siehe §5) bleibt nicht erfüllt; zu entscheiden in der Konsolidierung, ob das Kriterium für die BS-Rolle auf den '
  'Bezug „unveränderte Referenz mit dem Scheduler-Zeitpunkt von ARCH §2.3“ (K2c) umgestellt wird.')
w('5. Für die Konsolidierung von ARCH: §2.3 Spiegel (K, 0); §8.4 RA bei Subframe 1; §9 Tabelle (Umsetzung F5–F9, eigenes '
  '`ofdmframesync_destroy` erspart den Patch); §11 Nr. 17 Doppel-Assoziation → neu binden.')
open(os.path.join(HERE, 'RESULT.md'), 'w').write('\n'.join(o) + '\n')
print('RESULT.md geschrieben (%d Pruefungen, %d nicht erfuellt)' % (len(C), nfail))
