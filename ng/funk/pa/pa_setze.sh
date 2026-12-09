#!/bin/bash
# pa_setze.sh NAME=WERT [NAME=WERT ...] : Einstellungen der BS über die Weboberfläche setzen und übernehmen (das Programm
#   startet neu), warten bis das UE wieder angemeldet ist, dann den Stand der Vorverzerrung und Spitzenbegrenzung drucken.
#   Beispiel: pa_setze.sh VORVERZ=1 SPITZE_DB10=75     Board: PA_BOARD (Vorgabe ${HNAP_BS:-192.168.2.156})
U=http://${PA_BOARD:-192.168.2.156}:8080
[ $# -ge 1 ] || { echo "Aufruf: pa_setze.sh NAME=WERT [NAME=WERT ...]"; exit 2; }
J=$(python3 -c 'import json, sys
print(json.dumps({"werte": {a.split("=")[0]: int(a.split("=")[1]) for a in sys.argv[1:]}, "uebernehmen": True}))' "$@") || exit 2
A=$(curl -s -m 60 -H 'Content-Type: application/json' --data-binary "$J" "$U/api/einstellungen")
echo "$A" | grep -q '"ok": true' || { echo "nicht übernommen: $A" | cut -c1-300; exit 1; }
for i in $(seq 60); do
  sleep 2
  S=$(curl -s -m 5 "$U/api/status")
  echo "$S" | grep -q '"laeuft": false' || continue
  echo "$S" | grep -q '"angemeldet": true' && break
done
sleep 12                                                           # die Zeile "Vorverz:" kommt alle 10 s
curl -s -m 5 "$U/api/status" | python3 -c 'import json, sys
d = json.load(sys.stdin)
w, e, f = d.get("werte", {}), d.get("einstellungen", {}), d.get("funk", {})
print("angemeldet %s, tx_db %s, DL-Stufe %s | %s | %s" % (
    w.get("angemeldet"), f.get("tx_db"), w.get("dl_stufe"),
    ", ".join("%s=%s" % (k, e.get(k)) for k in ("TX_DB", "VORVERZ", "SPITZE_DB10")),
    ", ".join("%s=%s" % (k, v) for k, v in sorted(w.items()) if k.startswith(("vorverz", "spitze")))))'
