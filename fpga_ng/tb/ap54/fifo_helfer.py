#!/usr/bin/env python3
"""fifo_helfer.py FIFO PROTOKOLL ANTWORT... - Attrappe eines Treiberattributs mit eigenem Ruecklesewert (tb/ap54).

Je ANTWORT ein Zyklus: warten, bis jemand in das FIFO schreibt, alles bis zum Schliessen lesen und an PROTOKOLL
anhaengen (eine Zeile, Python-repr); danach warten, bis jemand liest, und ANTWORT + Zeilenende liefern. So liest
hnap_up.sh nach 'echo 2048000 > Attribut' z. B. 2047999 zurueck (KORREKTURPLAN AP-54 K9 'exakte Frequenzpruefung')
oder 'abc' (K5, I2). Der Aufrufer beendet den Prozess nach dem Lauf; ein haengendes open ist dann ohne Belang.
"""
import sys


def main():
    fifo, protokoll = sys.argv[1], sys.argv[2]
    for antwort in sys.argv[3:]:
        with open(fifo, 'rb') as f:
            daten = f.read()
        with open(protokoll, 'a') as p:
            p.write(repr(daten) + '\n')
        with open(fifo, 'wb') as f:
            f.write(antwort.encode() + b'\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
