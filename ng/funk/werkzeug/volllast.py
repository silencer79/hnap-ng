#!/usr/bin/env python3
"""volllast.py ZIEL PORT [KBIT] - UDP-Last ohne Verbindungsaufbau (läuft auf dem Board, gestartet von volllast.sh)

Sendet KBIT kbit/s (Vorgabe 1200) in 1200-Byte-Paketen an ZIEL:PORT und nimmt auf PORT entgegen, was die Gegenseite
schickt; mit KBIT 0 nur entgegennehmen. Anders als iperf3 braucht das keinen Rückweg: bei voller Last in beiden
Richtungen bleibt iperf3 beim Aufbau hängen, weil seine Antwortpakete in der vollen Warteschlange der Gegenrichtung
verloren gehen. Fällt die Strecke weg (Programm startet neu), sendet das Skript einfach weiter, sobald tap0 wieder
da ist.
"""
import socket
import sys
import time

ziel, port = sys.argv[1], int(sys.argv[2])
kbit = float(sys.argv[3]) if len(sys.argv) > 3 else 1200.0
N = 1200
dt = N * 8 / (kbit * 1000.0) if kbit > 0 else 0.05
paket = bytes(N)
s = None
t = time.monotonic()
while True:
    try:
        if s is None:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind(("0.0.0.0", port))
            s.setblocking(False)
        try:
            while True:
                s.recv(2048)                       # Last der Gegenseite wegwerfen
        except BlockingIOError:
            pass
        try:
            if kbit > 0:
                s.sendto(paket, (ziel, port))
        except BlockingIOError:
            pass
    except OSError:
        if s is not None:
            s.close()
        s = None
        time.sleep(1)
        t = time.monotonic()
        continue
    t += dt
    w = t - time.monotonic()
    if w > 0:
        time.sleep(w)
    elif w < -0.5:
        t = time.monotonic()
