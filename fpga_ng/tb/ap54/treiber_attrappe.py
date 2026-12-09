#!/usr/bin/env python3
"""treiber_attrappe.py IIO PROTOKOLL ATTR=ART... - Rueckleseformat des ad9361-Treibers fuer einzelne Attribute
(tb/ap54, Nachschaerfung 2026-11-25).

Jedes ATTR ist ein FIFO unter dem Verzeichnis IIO. Es darf erst spaeter entstehen (die udevadm-Attrappe legt das Geraet
beim Binden an; die Fallaktion nach_anlegen.sh ersetzt die Attributdateien dann durch FIFOs); der Faden wartet, bis
der Pfad ein FIFO ist. Zyklus je Attribut, wie ein sysfs-Attribut mit store/show:
  1. warten, bis jemand schreibt, und alles bis zum Schliessen lesen (store);
  2. den RueckleseText nach ART bilden;
  3. warten, bis jemand liest, und den RueckleseText mit Zeilenende liefern (show).
Ins PROTOKOLL kommt je Schritt eine Zeile: 'W<TAB>ATTR<TAB>repr(geschrieben)<TAB>Rueckleseform' (nach dem Schliessen
durch den Schreiber) bzw. 'R<TAB>ATTR<TAB>Rueckleseform' (sobald ein Leser verbunden ist, vor dem Liefern). hnap_up.sh liest jedes dieser Attribute nur in setze, direkt nach dem Schreiben;
stumm schreibt ohne zu lesen, aber nur am Ende eines Laufs (abbruch, stopp). Der Aufrufer beendet den Prozess nach
dem Lauf; ein haengendes open ist dann ohne Belang.

ART (Rueckleseformat, belegt an den Board-Protokollen der TETRA-Inbetriebnahme mit demselben Treiber auf demselben
Board; TV2 = /home/kevin/claude-ralph/tetra-v2):
  dB    ganze Zahl N -> 'N.000000 dB'
        [TV2/results/2026-10-15_erstkontakt/run_1/rohlog/board_protokoll.txt:777 ('-89.000000 dB'), :784
        ('71.000000 dB', in_voltage0_hardwaregain), :789 ('-10.000000 dB', out_voltage1_hardwaregain), :829, :838;
        TV2/results/2026-10-18_g64_board/run_1/rohlog/board_protokoll.txt:5577-5578, :5589-5590, :5610-5611 - dort
        von tetra_hochlauf.sh mit der Vergleichsart dB geprueft und angenommen]
  rate  ganze Zahl N -> N - 1 (4608000 liest 4607999: EK :830, :872; g64 :5579, :5591)
  lo    ganze Zahl N -> N - 2 (430650000 liest 430649998, 438250000 liest 438249998: EK :831-832, :873-874;
        g64 :5580-5581, :5592-5593)
Die Abweichungen -1/-2 Hz sind die bei 4,608 MS/s und 430/438 MHz gemessenen; bei 2,048 MS/s und 434/439 MHz sind
die Rueckleswerte nur am Geraet bekannt (docs/11 R3). Die Attrappe nutzt sie als Beispiel einer Rundung innerhalb
der Toleranz von +-100 Hz (tetra_hochlauf.sh:50-53). Text-, Bandbreiten- und FIR-Attribute bleiben gewoehnliche
Dateien: Sie lesen genau den geschriebenen Wert zurueck (fast_attack, 200000, fdd, auto: EK :833-837, g64
:5582-5586); fuer 1703632/1701126 und filter_fir_en ist das nur am Geraet pruefbar.
Ein Wert, der keine ganze Zahl ist, liefert 'UNGUELTIG <Text>' (der Treiber wiese ihn beim Schreiben ab; hnap_up.sh
schreibt nur ganze Zahlen).
"""
import os
import re
import stat
import sys
import threading
import time

ARTEN = ('dB', 'rate', 'lo')


def rueckleseform(art, daten):
    s = daten.decode('latin-1').strip()
    if not re.fullmatch(r'-?[0-9]{1,12}', s):
        return 'UNGUELTIG ' + s
    n = int(s)
    if art == 'dB':
        return '%d.000000 dB' % n
    if art == 'rate':
        return '%d' % (n - 1)
    return '%d' % (n - 2)


def bediene(pfad, attr, art, protokoll, sperre):
    while True:
        try:
            if stat.S_ISFIFO(os.stat(pfad).st_mode):
                break
        except OSError:
            pass
        time.sleep(0.002)
    while True:
        with open(pfad, 'rb') as f:                 # blockiert, bis jemand zum Schreiben oeffnet
            daten = f.read()                        # bis der Schreiber schliesst
        wert = rueckleseform(art, daten)
        with sperre:
            with open(protokoll, 'a') as p:
                p.write('W\t%s\t%r\t%s\n' % (attr, daten, wert))
        with open(pfad, 'wb') as f:                 # blockiert, bis jemand zum Lesen oeffnet
            # erst protokollieren, dann liefern: so steht die Zeile sicher im Protokoll, bevor der Leser weiterlaeuft
            with sperre:
                with open(protokoll, 'a') as p:
                    p.write('R\t%s\t%s\n' % (attr, wert))
            f.write(wert.encode('latin-1') + b'\n')


def main():
    iio, protokoll = sys.argv[1], sys.argv[2]
    sperre = threading.Lock()
    faeden = []
    for arg in sys.argv[3:]:
        attr, art = arg.split('=', 1)
        if art not in ARTEN:
            print('treiber_attrappe: unbekannte Art %s' % art, file=sys.stderr)
            return 2
        t = threading.Thread(target=bediene, args=(os.path.join(iio, attr), attr, art, protokoll, sperre),
                             daemon=True)
        t.start()
        faeden.append(t)
    for t in faeden:
        t.join()
    return 0


if __name__ == '__main__':
    sys.exit(main())
