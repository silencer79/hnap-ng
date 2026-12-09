# Werkzeuge für die Funkversuche an den beiden Boards

Wiederhergestellt am 2026-11-28 nach dem Rechnerausfall aus dem Sitzungsprotokoll (vorher nur im flüchtigen
Scratchpad). `b.sh BOARD befehl…` ist der einzige Zugang; das Passwort steht in keiner Datei auf der Platte,
sondern nur in `/run/user/1000/hnap_pw` (tmpfs, Modus 600) und ist nach jedem Neustart des Rechners weg.
Board 1 = 192.168.2.156 (BS), Board 2 = 192.168.2.36 (UE). 

`c1a_hoch.sh` entsteht aus `m2_hoch.sh` durch Ersetzen des Bitstromnamens (für C2 genauso). Nicht wiederhergestellt: `c1a_plmess.sh`.
