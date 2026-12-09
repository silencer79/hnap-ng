"""ap52_report.py - RESULT.md von AP-52 aus der Zusammenfassung von run_ap52.py (nur Darstellung, keine Bewertung)"""
import json

KRIT = [
    ('K1', 'R1a deterministisch: TX-LO-Schreibvorgang wartet auf Semaphor; Freigabe erst nach ≥ 1000 weiteren '
           'pl_radio_frame_ctl-Aufrufen samt AGC-Aufträgen; Frist 30 s; kein Haken mit der gettid des Ereignisfadens'),
    ('K2', 'R1b Wanduhr unter der Sperre: ≥ 4000 Aufrufe im 1-ms-Raster (clock_nanosleep TIMER_ABSTIME), ≥ 20 Frames '
           'mit AGC, LO nach 16 Frames, Verzögerungen eingespeist; größte Dauer ≤ 2 ms, Median ≤ 0,05 ms, Verspätung ≤ 5,8 ms; '
           'loadavg'),
    ('K3', 'R2 Endzustand nach pl_radio_worker_stop: zuletzt angeforderte Werte in beiden Verstärkungen, RX-LO = dl_lo + d, '
           'TX-LO = ul_lo + d, jede LO-Datei genau einmal'),
    ('K4', 'R3 gain_control_mode genau einmal (pl_radio_set_manual), out_voltage1_hardwaregain nie, alle Schreibvorgänge '
           'über den Haken'),
    ('K5', 'R4 Funkfaden SCHED_OTHER, auch wenn der Erzeuger auf SCHED_BATCH steht'),
    ('K6', 'R5 Quelltext: nach der Zeile mit sched_setscheduler kein pl_radio_set_rxgain/_txgain/_lo/_manual/_bw/_rate/'
           'pl_radio_load_fir'),
    ('K7', 'R6 tb/ap50/unit/radio_check.c mit dem neuen pl_radio.c wie run_ap50.py:196 → RESULT PASS'),
    ('K8', 'R7 Wächter: fällig genau alle 100 ms (erste Prüfung bei 100 ms); ok für 85890/85908, nicht für 85889/85909/0; '
           'Quelltext der while-Schleife'),
    ('K9', 'R8 Mutanten an Kopien, alle erkannt'),
    ('K10', 'R9 gcc -std=gnu11 -Wall -Wextra -Werror -fsyntax-only ohne Meldung; pl_adi_setup, PL_ADI_, 0x251 entfallen'),
    ('K11', 'R10 K12-Teilprüfung in scratch/ap52/tree: drei make -B-Varianten, nm, 22 ARM-Quellen, vier Programme '
            'gebunden, radio_check'),
    ('K12', 'rtl/ sha256-gleich sha_quellen_nach.txt; make -C tb/ap52 all unter der Sperre mit Exit 0'),
]

NUR_GERAET = [
    'tatsächliche sysfs-Dauern am Board; 7 ms bis 1,4 s sind TETRA-Messungen (docs/11:241); hier sind sie im Haken '
    'nachgebildet',
    'SCHED_FIFO des Ereignisfadens am Board und CNT_LATE im Dauerlauf (ARCH §16.1 Nr. 22); hier ist SCHED_FIFO nicht '
    'verfügbar (ulimit -r = 0), R1b lief mit SCHED_OTHER',
    'CNT_LATE während der LO-Nachstimmung und ob sie in eine sendefreie Phase gehört (M6, docs/11:244-245,886); hnap_pl '
    'meldet dafür „[CLIENT] LO-Nachstimmung … beauftragt, CNT_LATE …“ und „[CLIENT] LO nachgestimmt … nach … ms, CNT_LATE …“',
    'Wirkung der AGC am Signal (ARCH §16.1 Nr. 23)',
    'Wirkung des Taktwächters bei einem Takt- oder Ratenwechsel (etwa nach einem fremden Neubinden) am Gerät',
    'Wirkung der Prioritätsvererbung der Auftragssperre unter SCHED_FIFO; hier ist nur das Protokoll '
    'PTHREAD_PRIO_INHERIT nachgewiesen (E R4, Nachschärfung)',
]

NACHSCHAERFUNG = [
    'X1 (Schreibreihenfolge rxgain, txgain, RX-LO, TX-LO aus Plan-Aufgabe 5 nur teilweise geprüft): neue harte Prüfung '
    'R2 `reihenfolge_im_auftragsblock_rxgain_txgain_rxlo_txlo` (`ap52_check r2o`: Block 1 = LO A, Funkfaden im '
    'TX-LO-Semaphor; Block 2 als LO B, txgain, rxgain abgelegt; geschrieben werden muss RX-LO A, TX-LO A, rxgain, txgain, '
    'RX-LO B, TX-LO B); Mutant M11',
    'X6 (PTHREAD_PRIO_INHERIT der Auftragssperre ungeprüft): neue harte Prüfung R4 `auftragssperre_pthread_prio_inherit` '
    '(Protokoll des Attributs beim `pthread_mutex_init` über `-Wl,--wrap` und `pthread_mutexattr_getprotocol`; gesperrt '
    'trägt das Futex-Wort die TID des Besitzers, futex(2) „PI futex value policy“); Mutant M12',
    'X2 (Haken-Nullsetzung nur zufällig über Stapelreste geprüft): `ap52_check` und die R11-Attrappe belegen den Haken vor '
    '`pl_radio_open` mit 0xA5 vor; neue harte Prüfung R3 `pl_radio_open_setzt_haken_auf_null_vorbelegt` (Fehl- und '
    'Gutpfad); Mutant M13',
    'X5 (nachholender Wächter nur über die Wanduhr-Bedingung von R11 erkannt): neue harte Prüfung R7 '
    '`waechter_next_gleich_now_plus_100ms_nicht_nachholend` (7-ms-Schritte und eine Lücke von 1 s gegen das Modell '
    '„next = now + 100 ms“ aus Plan-Aufgabe 7); Mutant M14',
    'Nachweis an Kopien der Abnahmemutanten X0–X8 vor und nach der Nachschärfung: '
    '`scratch/nachschaerfung_ap52/mutanten_nachweis.log`; Einzelheiten in `docs/abweichungen/ap52.md` Abschnitt 10',
]

OFFEN = [
    'LO-Nachstimmung in sendefreier Phase (docs/11:244-245): Messung M6 am Gerät; der Auftrag läuft heute sofort nach '
    'dem 16. Frame im Funkfaden',
    'Reihenfolge beim Programmende: pl_radio_worker_stop (offene Aufträge, im ungünstigsten Fall ein TX-LO-Schreibvorgang '
    'von etwa 1,4 s) läuft wie im Plan vor dem CTRL-Schreiben „Sender aus“ (Zeile nach der Schleife). Beim Wächterfall ist '
    'rf_enable vorher gelöscht; bei SIGINT/SIGTERM verzögert sich „Sender aus“ um die Restdauer. Am Gerät beobachten',
    'Dokumentabschnitte (ARCH §2.3, §4.3, §9, §16.1 Nr. 22/23, PLAN AP-50 [Stufe 4], D07 §5.5) zieht die '
    'Schlusskonsolidierung nach (docs/abweichungen/ap52.md)',
]


def _j(v, n=600):
    s = json.dumps(v, ensure_ascii=False, default=str)
    return s if len(s) <= n else s[:n] + ' …'


def _mess(c):
    w, n = c['wert'], c['name']
    try:
        if n.startswith('tx_lo_blockiert'):
            return ('Eintritt TX-LO nach %s ms; %s Aufrufe und %s AGC-Aufträge nach dem Eintritt, Freigabe nach %s ms; '
                    'Zeitüberschreitung Eintritt/Aufrufe %s/%s; %s Haken-Ausführungen, davon im Ereignisfaden %s (tids %s, '
                    'Ereignisfaden %s)' % (w['eintritt_tx_lo_nach_ms'], w['aufrufe_nach_eintritt'],
                                          w['agc_auftraege_nach_eintritt'], w['freigabe_nach_ms'],
                                          w['zeitueberschreitung_eintritt'], w['zeitueberschreitung_aufrufe'],
                                          w['haken_ausfuehrungen'], w['davon_im_ereignisfaden'], w['tids_der_haken'],
                                          w['ev_tid']))
        if n.startswith('wanduhr'):
            return ('%s Aufrufe; größte Dauer %s ms, Median %s ms; größte Verspätung %s ms (Median %s ms); %s Frames mit '
                    'AGC-Auftrag; LO-Auftrag bei Aufruf %s (0-basiert, = 16. Frame); Verzögerungen (kleinste gemessene '
                    'Haken-Dauer) %s; Haken im Ereignisfaden %s; SCHED_FIFO-Versuch rc=%s, Policy des Ereignisfadens %s; '
                    'loadavg vor „%s“, nach „%s“' %
                    (w['aufrufe'], w['groesste_dauer_ms'], w['median_dauer_ms'], w['groesste_verspaetung_ms'],
                     w['median_verspaetung_ms'], w['frames_mit_agc_auftrag'], w['lo_auftrag_bei_aufruf'],
                     _j(w['verzoegerungen_eingespeist_min']), w['haken_im_ereignisfaden'], w['sched_fifo_rc'],
                     w['ereignisfaden_policy'], w['loadavg_vor'], w['loadavg_nach']))
        if n.startswith('zusammenfassung'):
            return ('angefordert rx %s → geschrieben %s; tx %s → %s; LO %s; rx vor Freigabe erledigt %s' %
                    (w['angefordert_rx'], w['geschrieben_rx'], w['angefordert_tx'], w['geschrieben_tx'], w['lo'],
                     w['rx_vor_freigabe_erledigt']))
        if n.startswith('endzustand'):
            return ('Datei rx %s (angefordert %s), TX1 %s (%s), RX-LO %s (Soll %s), TX-LO %s (Soll %s), d = %s; '
                    'Schreibvorgänge RX-LO/TX-LO %s/%s, RX-LO direkt vor TX-LO %s; angenommen/ausgeführt je Art %s' %
                    (w['rx_datei'], w['rx_zuletzt_angefordert'], w['tx1_datei'], w['tx1_zuletzt_angefordert'],
                     w['rx_lo_datei'], w['rx_lo_soll'], w['tx_lo_datei'], w['tx_lo_soll'], w['d'],
                     w['rx_lo_schreibvorgaenge'], w['tx_lo_schreibvorgaenge'], w['rx_lo_direkt_vor_tx_lo'],
                     w['auftraege_angenommen_ausgefuehrt']))
        if n.startswith('modus_einmal'):
            return ('gain_control_mode %s× (erster Schreibvorgang %s), out_voltage1 %s× (Datei %s), alle über den Haken %s, '
                    '%s Schreibvorgänge' % (w['gain_control_mode_schreibvorgaenge'], w['erster_schreibvorgang'],
                                            w['out_voltage1_schreibvorgaenge'], w['out_voltage1_datei'],
                                            w['alle_ueber_den_haken'], w['schreibvorgaenge']))
        if n.startswith('funkfaden_sched'):
            return ('Erzeuger SCHED_BATCH (rc %s, Policy %s); Funkfaden Policy %s (SCHED_OTHER = 0), Priorität %s' %
                    (w['rc_batch'], w['creator_policy'], w['worker_policy'], w['worker_prio']))
        if n.startswith('nach_sched'):
            return ('sched_setscheduler in Zeile %s; Aufrufe danach %s; davor %s' %
                    (w.get('zeile_sched_setscheduler'), w.get('aufrufe_danach'), w.get('aufrufe_davor')))
        if n.startswith('waechter_faellig'):
            return ('fällig ab t = 0 bei %s, %s Fälligkeiten in 2 s, gleich 100-ms-Raster %s; ab 5 s (Schritt 1 ms) gleich '
                    'Raster %s; ok-Proben %s; Gutbereich %s' %
                    (w['faellig_ab_0_schritt_1us'], w['anzahl_0_2s'], w['gleich_100ms_raster'],
                     w['faellig_ab_5s_schritt_1ms_gleich_raster'], _j(w['ok_probe']), w['gutbereich']))
        if n.startswith('waechter_in_der'):
            return 'while-Schleife ab Zeile %s; gefunden %s' % (w.get('while_ab_zeile'), _j(w.get('gefunden')))
        if n.startswith('reihenfolge_im_auftragsblock'):
            return ('Block 2 (abgelegt als LO, txgain, rxgain) geschrieben als %s (Soll %s); ganze Folge gleich Soll %s; '
                    'Haken-tids %s (Hauptfaden %s); ausgeführt je Art %s; LO vor Freigabe erledigt %s' %
                    (w['block2_ist'], w['block2_soll'], w['gleich_soll'], w['tids_der_haken'], w['main_tid'],
                     w['ausgefuehrt_je_art'], w['lo_vor_freigabe_erledigt']))
        if n.startswith('pl_radio_open_setzt_haken'):
            return ('Haken vorbelegt (0xA5, NULL-Felder vorher %s); Fehlpfad rc %s, wr/wr_ctx NULL %s/%s; Gutpfad rc %s, '
                    'wr/wr_ctx NULL %s/%s' % (w['vorbelegt_null_felder'], w['rc_fehlpfad'], w['fehlpfad_wr_null'],
                                             w['fehlpfad_ctx_null'], w['rc_gutpfad'], w['gutpfad_wr_null'],
                                             w['gutpfad_ctx_null']))
        if n.startswith('auftragssperre_pthread'):
            return ('pthread_mutex_init der Sperre %s×, Protokoll %s (PTHREAD_PRIO_INHERIT = %s); gesperrt: Futex-Wort %s, '
                    'TID-Teil %s, TID des Sperrers %s' %
                    (w['mu_inits_bei_start'], w['mu_protokoll'], w['PTHREAD_PRIO_INHERIT'], w['futex_wort'],
                     w['futex_wort_tid'], w['tid_sperrer']))
        if n.startswith('waechter_next_gleich'):
            return ('7-ms-Schritte: fällig bei %s, %s Fälligkeiten (Soll %s), gleich Modell %s; Lücke: Zeiten %s µs → fällig '
                    '%s (Soll %s)' % (w['schritt_7ms_ist'], w['schritt_7ms_anzahl_ist_soll'][0],
                                       w['schritt_7ms_anzahl_ist_soll'][1], w['schritt_7ms_gleich'],
                                       w['luecke_zeiten_us'], w['luecke_faellig_ist'], w['luecke_faellig_soll']))
        if n.startswith('hnap_pl_main_'):
            keys = ('rc', 'ctrl_schreibvorgaenge', 'waechter_meldung', 'stat_lclk_lesungen', 'abstand_ms_min_max',
                    'vor_sched_synchron', 'gain_control_mode', 'tx2', 'tx1_zuletzt', 'tx1_minus89_nach_ctrl_schreiben',
                    'haken_im_ereignisfaden_nach_sched', 'lo_beauftragt', 'lo_fertig', 'rx_lo', 'tx_lo', 'haken')
            return '; '.join('%s %s' % (k, _j(w[k], 160)) for k in keys if k in w)
        if n.startswith('M'):
            return 'Gruppe %s meldet %s (%s s)' % (w.get('gruppe'), w.get('gruppe_meldet'), w.get('sek')) \
                if 'gruppe' in w else _j(w)
        if n.startswith('k12_teil'):
            return ('Overlay rc %s (%s s, „%s“); drei Dateien gleich dem geprüften Baum %s; Bau %s; nm %s; ARM %s Quellen, '
                    'Fehler %s, gebunden %s; radio_check %s; zusammen %s s' %
                    (w['overlay']['rc'], w['overlay']['sek'], w['overlay']['letzte_zeile'][:70],
                     w.get('drei_dateien_gleich_dem_geprueften_baum'), _j(w.get('bau')), w.get('nm_ofdmframesync'),
                     (w.get('arm') or {}).get('quellen'), (w.get('arm') or {}).get('fehler'),
                     _j((w.get('arm') or {}).get('gebunden')), w.get('radio_check'), w.get('sek')))
    except (KeyError, TypeError):
        pass
    return _j(w)


def protokoll(summary, voll=True):
    checks, meta = summary['checks'], summary['meta']
    hart = [c for c in checks if c['hart']]
    failed = [c for c in hart if not c['ok']]
    L = []
    L.append('# AP-52 – Echtzeit-Entkopplung der sysfs-Zugriffe (Funkfaden), gain_control_mode einmal, TX2 nie, ein '
             'ADI-Codepfad, Software-Taktwächter (C6) – Abnahmeprotokoll')
    L.append('')
    L.append('Erzeugt von `tb/ap52/run_ap52.py` (Aufruf `flock /home/kevin/claude-ralph/hnap/fpga/scratch/korrektur/'
             'schwer.lock make -C tb/ap52 all`). Lauf %s bis %s, %d s, Baum `%s`. %s' %
             (meta['beginn'], meta['ende'], summary['sekunden'], meta['baum'],
              '' if voll else '**Entwicklungslauf (Teilgruppen oder ohne Sperre) – zählt nicht als Abnahme.**'))
    L.append('Umgebung: %s; %s; %s Kerne; ulimit -r = %s. Alle Zahlen unten stammen aus diesem Lauf (Rohdaten: '
             '`build/summary.json`, Läufe unter `build/bin/lauf_*`, `build/bin/r11_*`, `build/mut/*`).' %
             (meta['gcc'], meta['glibc'], meta['nproc'], meta['ulimit_r']))
    L.append('')
    L.append('`HNAP_TB_RESULT ap52 %s checks=%d failed=%d secs=%d`' %
             ('PASS' if not failed and voll else 'FAIL', len(hart), len(failed), summary['sekunden']))
    L.append('')
    L.append('**Gesamtergebnis: %s**' % ('alle Abnahmekriterien K1–K12 erfüllt.' if not failed and voll else
                                        'nicht erfüllt: %s' % ', '.join('%s %s' % (c['k'], c['name']) for c in failed)))
    L.append('')
    L.append('## 1. Abnahmekriterien (KORREKTURPLAN.md „## AP-52“)')
    L.append('')
    L.append('| Kriterium | Prüfung | Messwert | Ergebnis |')
    L.append('|---|---|---|---|')
    for k, text in KRIT:
        cs = [c for c in checks if c['k'] == k]
        if not cs:
            L.append('| %s | %s | nicht gelaufen | **nicht erfüllt** |' % (k, text))
            continue
        ok = all(c['ok'] for c in cs if c['hart'])
        if k == 'K9':
            mess = '%d von %d Mutanten erkannt: %s' % (sum(c['ok'] for c in cs), len(cs), '; '.join(
                '%s → %s' % (c['name'], 'erkannt' if c['ok'] else 'NICHT erkannt') for c in cs))
        else:
            mess = ' <br> '.join('`%s`: %s' % (c['name'], _mess(c).replace('|', '/')) for c in cs)
        if k == 'K12':
            mess += ' <br> Exit-Code von make: 0 genau dann, wenn alle %d harten Prüfungen erfüllt sind (hier %s)' % \
                (len(hart), 'erfüllt' if not failed else 'nicht erfüllt')
        L.append('| %s | %s | %s | **%s** |' % (k, text, mess, 'erfüllt' if ok and (k != 'K12' or not failed) else
                                                'nicht erfüllt'))
    L.append('')
    L.append('## 2. Ergänzungen (hart in `make all`)')
    L.append('')
    L.append('| Prüfung | Messwert | Ergebnis |')
    L.append('|---|---|---|')
    for c in checks:
        if c['k'] in ('B', 'E', 'G'):
            L.append('| %s `%s` | %s | %s |' % (c['gruppe'], c['name'], _mess(c).replace('|', '/'),
                                               'erfüllt' if c['ok'] else 'nicht erfüllt'))
    L.append('')
    L.append('B = Bau der Prüfprogramme mit `gcc -std=gnu11 -Wall -Wextra -Werror -pthread` (Aufgabe 10). '
             'R11 = Funktionstest von `sw/hnap_pl_main.c` (unverändert übersetzt, nur `pl_radio_open` und '
             '`sched_setscheduler` per -D umgelenkt) mit echtem `sw/pl_radio.c` und Attrappen für pl_io, Andockschicht '
             'und MAC; stützt K6 (kein Haken im Ereignisfaden nach `sched_setscheduler`) und K8 (Wächter löscht rf_enable, '
             'TX1 → −89, Exit 3). G = Gegenproben der Prüfer. '
             'E in R2/R3/R4/R7 = Nachschärfung 2026-11-25 (Abschnitt 7).')
    L.append('')
    L.append('## 3. Last während R1b')
    L.append('')
    L.append('- /proc/loadavg vor R1b: `%s`' % meta.get('loadavg_vor_r1b', 'nicht gemessen'))
    L.append('- /proc/loadavg nach R1b: `%s`' % meta.get('loadavg_nach_r1b', 'nicht gemessen'))
    L.append('')
    L.append('## 4. Alle Einzelprüfungen')
    L.append('')
    for c in checks:
        L.append('- %s %s `%s`: %s — `%s`' % (c['k'], c['gruppe'], c['name'],
                                             'PASS' if c['ok'] else ('FAIL' if c['hart'] else 'info'), _j(c['wert'], 900)))
    L.append('')
    L.append('## 5. OFFEN')
    L.append('')
    for o in OFFEN:
        L.append('- ' + o)
    L.append('')
    L.append('## 6. Nur am Gerät')
    L.append('')
    for o in NUR_GERAET:
        L.append('- ' + o)
    L.append('')
    L.append('## 7. Nachschärfung 2026-11-25 (Abnahmebefunde, `scratch/korrektur/wf_umsetzung_ergebnis.json` „AP-52“)')
    L.append('')
    for o in NACHSCHAERFUNG:
        L.append('- ' + o)
    L.append('')
    return '\n'.join(L)

