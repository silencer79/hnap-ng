# diag_ktx.py NAME CFO_HZ MAX_SF [ES_DB] [K0] [modell] : Diagnoselauf der Systemprobe (RTL, zwei ng_core, hnap_ng mit MAC) –
# Anmeldung, dann ab Unterrahmen K0 (Vorgabe 40) eine Frequenzablage NUR im DL (wie der verstellte RX-LO am Gerät). Gibt je
# Steuerpaket (Typ 10) des UE die Ablage aus dem Empfangskontext aus (W2 = dtheta). Mit "modell": dazu die Auswertung des
# Prüfstands (Pakete gegen das Rahmenmodell). Es bleiben nur NAME.log/.plan/.stdout in build_s3/lauf.
import os as _os_hr; HNAP_ROOT = _os_hr.environ.get("HNAP_ROOT") or _os_hr.path.abspath(_os_hr.path.join(_os_hr.path.dirname(_os_hr.path.abspath(__file__)), "../../.."))
import os, sys, re
os.environ["C3_STUFE"] = "3"
C3 = HNAP_ROOT + "/ng/tb/c3"
sys.path.insert(0, C3)
os.chdir(C3)
import run_c3 as rc
name, cfo, max_sf = sys.argv[1], float(sys.argv[2]), int(sys.argv[3])
es = float(sys.argv[4]) if len(sys.argv) > 4 else 30.0
k0 = int(sys.argv[5]) if len(sys.argv) > 5 else 40
plan = ["%d 0 M kanal 0 %.2f 0 %.2f" % (k0, es, cfo)]
L = rc._s3(rc._s2_mac("s2_" + name, plan, max_sf, ["anmeldung"], c2cfg="harq=1 toene=1", seed=71))
rc.ALLE.append(L)
if "nursim" not in sys.argv and "nurlesen" not in sys.argv or "sim" in sys.argv:
    P = rc.schritt_lauf([L["name"]], nur_sim=True)
    for p in P: print(p[0], "OK  " if p[2] else "FAIL", p[1], "|", p[3])
    try: os.remove(os.path.join(rc.ERG, "_sim_%s.json" % L["name"]))
    except OSError: pass
log = os.path.join(rc.LAUF, L["name"] + ".log")
SF = 696320.0
w = []
for z in open(log, errors="replace"):
    a = z.split()
    if len(a) > 12 and a[1] == "PKT" and a[2] == "1" and a[4] == "10":
        x = int(a[13], 16); x -= (1 << 32) if x & 0x80000000 else 0
        w.append((int(a[0]) / SF, x * 256000.0 / 4294967296.0))
print("Typ-10-Pakete des UE: %d; Ablage aus dem Kontext je Paket ab K %d (K:Hz):" % (len(w), k0 - 4))
print(" ".join("%.0f:%+.0f" % (k, hz) for k, hz in w if k >= k0 - 4))
sp = [hz for k, hz in w if k >= k0 + 20]
if sp: print("ab K %d: Mittel %+.1f Hz, min %+.1f, max %+.1f; eingestellt %+.1f Hz -> Maßstab %.2f" % (k0 + 20, sum(sp) / len(sp), min(sp), max(sp), cfo, (sum(sp) / len(sp)) / cfo if cfo else 0))
if "modell" in sys.argv:
    n, PP, Z = rc.werte_lauf(L)
    for p in PP: print(p[0], "OK  " if p[2] else "FAIL", p[1][:150], "|", str(p[3])[:200])
