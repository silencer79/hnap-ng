#!/usr/bin/env python3
"""run_tx_top.py – Prüfstand der NG-Sendekette ng/rtl/ng_tx_top.v (ng_tx_ctl, ng_tx_coder) im Kernaufbau gegen das
Rahmenmodell ng/sim/rahmen_fest.py, Bit für Bit über den ganzen Abtaststrom.

Aufruf (schwerer Lauf, nur in der Slice):
  systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_top all
      (= python3 ng/tb/tx_top/run_tx_top.py; Verilator-Bau mit -j 4, Läufe nacheinander)
  … make -C ng/tb/tx_top synth   (= run_tx_top.py --synth: Vivado 2022.2 out of context, ng_tx_top, 10 ns, mit
      Platzieren und Verdrahten; Abschnitt „Synthese“ in ergebnis.txt)
  run_tx_top.py --nur NAME[,NAME]   nur diese Läufe (ohne Lint, Mutanten), zur Fehlersuche

Aufbau: tb_tx_top.v (hnap_timebase, ng_axil_regs mit TXMEM und Latch, ng_ldpc_rom, ng_tx_top mit symtab_ng1; die
Prüfstands-Software schreibt TXMEM, ASSIGN, TX_DESC, UE_ULCTRL, UE_RACH und COMMIT je Unterrahmen wie
fpga_ng/sw/phy_pl_bs.c / phy_pl_ue.c). Sollwerte ausschließlich aus rahmen_fest.rahmen (ldpc_fest, schlitz_fest,
fpga/model/hnap_fxp/tx.py); kein Sollwert stammt aus dem RTL oder einer Simulation.

Prüfpunkte (jeder zählt in checks):
  K1  verilator --lint-only -Wall: ng_top (Wurzel, alle sieben Einbau-Module mit Untermodulen) und ng_tx_top einzeln
  K2  rahmen_fest --selbsttest (Einzelschlitz = schlitz_fest, alte Symbole = tx.py, G33, symtab_ng1 = ROM-Datei)
  K3  Verilator-Bau
  K4  je Lauf: Abtaststrom I/Q (hinter ng_txlp) Wert für Wert, Sättigungsmerker, tx_first, PTT (UE), lückenlose
      Sendepositionen, tx_stb 4 Takte nach tb_stb, Coder-Aufträge (kind, Stufe, rv, Parität, Slot) in Reihenfolge,
      erwartete Fehlerpulse je err_vec-Bit, Software ohne Fehler, Lauf beendet
  K5  Frist: kein err_vec[2] bei Stufe 14 in vier Schlitzen in Folge (128 Takte je Abtastwert), Reserve des Coders bis
      zur Auswertung des ersten Datensymbols; Gegenprobe LATCH_LEAD = 1 zeigt err_vec[2] (wie das Modell vorhersagt)
  K6  win_en = txlp_en = 0: alle Abtastwerte alter Symbole = fpga/model/hnap_fxp/tx.py (Bestand), Takt tb_stb -> tx_stb
  K7  128 und 390/391 Takte je Abtastwert liefern denselben Strom
  K8  Mutanten in ng_tx_coder, ng_tx_ctl, ng_tx_top: jeder muss in mindestens einem Lauf als Abweichung auffallen
Schreibt ergebnis.txt, letzte Zeile  NG_TB_RESULT tx_top PASS checks=<n> failed=0  (bzw. FAIL).
Danach Baureste löschen: obj_dir, alle Dateien über 1 MB in build/.

Stand C1 (Arbeitspaket C1.9, Teil Sender; ng/fpga/einbau_plan_c.md §2.1 Nr. 2-4, ng/fpga/c1_naht.md §3): Steuerbereich
mit sw_en = 1 und Symboltafel symtab_ng2. K1-K8 sind unverändert (Tafel symtab_ng1, sw_en = 0, 147 Prüfpunkte); neu:
  K9  je Lauf sw_*: dieselben Vergleiche wie K4 gegen rahmen_fest mit sw_en = 1 (Abtaststrom Wert für Wert, Aufträge
      samt kind 6, Fehlerpulse, Mapper), dazu ERR_STATUS.budget/tx_sat = Modell (0 in allen Läufen ohne Sättigung)
  K10 Coder-Auftrag kind 6: Schreibfolge in den Bitspeicher = Naht §3 (Einträge k = 0, 1, 2, je j = 0 … 80n − 1 die
      Adresse 9728 + 80·s0 + j mit Ring_k[j mod L]), Endstand der drei SE = rahmen_fest.steuer[…]["se"], done_len, Takte =
      1 + Σ (80·n + R) (Kopf ng_tx_coder.v), Symbol-Aufträge von SREF und SE (send, cells) = Modell, Abdeckung
  K11 ue_u2_akt am UE: steigt am lt-Punkt des NG_REF von U2, wenn U2 gesendet wird, fällt bei der Auswertung des
      letzten Symbols; Abstand zum frühesten SREF-Ereignis (Naht §3: 135 Abtastwerte nach Beginn von DL 0) >= 68
  K12 Mutanten auf den neuen Wegen (Ringadresse, Basis 9728 + 80·SE, Überdeckung, Pilotzeile, SREF/Piloten immer,
      ns_last bei SE, Bitfolge im Ringbyte, Ringumlauf, tx_swkill, AL3)
Der ganze Prüfstand dauert länger als 600 s; deshalb in Schritten (jeder für sich in der Slice, Makefile):
  run_tx_top.py --teil 1   K1, K2, K3, Läufe K4-K7 (symtab_ng1)          gemessen 93 s
  run_tx_top.py --teil 2   Läufe sw_* mit K9-K11 (symtab_ng2, sw_en = 1)  gemessen 64 s
  run_tx_top.py --teil 3   Mutanten K8 (Bestand, 15)                       gemessen 277 s
  run_tx_top.py --teil 4   Mutanten K12 0-7 (neue Wege)                    gemessen 109 s
  run_tx_top.py --teil 5   Mutanten K12 8-14 (neue Wege)                   gemessen 116 s
  run_tx_top.py --abschluss  ergebnis.txt aus build/erg/teil*.json, Baureste löschen
  run_tx_top.py            alles nacheinander (über 600 s)
Entscheidung C1.9 (Länge des Rings): Das Feld SW_TAB.ring_l ist 7 bit breit ([22:16], ng_regs.yaml, Naht §7.3,
  M_SW_TAB 0x007F0FFF in ng_axil_regs); L = 128 und L > 128 kommen deshalb nie bei der PL an. Der Prüfstand schreibt die
  verlangte Länge wie pl_sw_tab_wert (HNAP_FLD_PREP schneidet auf 7 bit) und gibt dem Modell den Feldwert L mod 128
  (128 -> 0: Eintrag übergangen). Geprüft werden L = 72, 1, 8, 71, 127, 0 und 128 (-> 0).

Stand C2 (Arbeitspaket C2.8 schreibt die Quellen, C2.14 lässt sie laufen; ng/fpga/c2_naht.md §1 Nr. 2, §2, §3):
Tonsymbole T1/T2 des UE (Typ 13) mit Symboltafel symtab_ng3 (über das Fenster SYMTAB geladen), NG_CFG[4] = sw_en und
NG_CFG[6] = ton_en. K1–K12 bleiben unverändert (263 Prüfpunkte, Schritte 1–5); neu:
  K13 je Lauf ton_*: alle Vergleiche von K4 (Abtaststrom Wert für Wert, Sättigung, tx_first, PTT, Aufträge, Fehlerpulse)
      gegen den Sollstrom = rahmen_fest (Stand C1, Tafel symtab_ng2, ohne Töne) mit den gesendeten Tonsymbolen nach
      ton_fest S-T1 … S-T3 (ton_zellen, IFFT, Fenster W1 mit den Nachbarperioden, Summe, G33; PTT des Tonsymbols = la_on
      am Punkt P), dazu K11 (ue_u2_akt) und die Tonprüfungen: Symbol-Aufträge Typ 13 (send, Töne 0–7, SR, SR-Ton),
      la_on an UL 14/30, ue_sr_done, cnt_ton_tx je Tonsymbol, ue_ton_st, ue_t2_akt (Flanken an P von T2 und am
      Latch-Punkt lt 63, Abstand zum frühesten SREF-Ereignis >= 272 + Vorlauf, Naht §8 Z8), UE_TON gelesen ([0] sr,
      [29:16] Status), Zahl der eingespielten q_ok. Die Regel (Masken, PTT, Merker) rechnet ton_ablauf() unabhängig vom
      RTL nach c2_naht.md §2.3/§3.2 in Sendepositionen, die Maske selbst mit ton_fest.quittungsmaske.
  K14 Abdeckung über alle Läufe: jede Zeile der Regel §2.3 (T1 F/E/B/aus, T2 E/B/F/aus, Sperre durch e23, Quittung mit
      und ohne SR, nur SR, PTT ohne Ton), q* = 0 … 3, n = 1 … 5 Töne, q_ok nach B und mit falschem Unterrahmen, D3 im
      Bericht des Folgeunterrahmens; 390/391 und 128 Takte liefern denselben Strom; mit ton_en = 0 bzw. sw_en = 0 ist
      Typ 13 LEER (Strom = Stand C1, keine Tonsignale).
  K15 Tafeln: SYMTAB3 = symtab_ng2 mit genau vier geänderten Worten (Naht §1 Nr. 2) = ng/rtl/rom/symtab_ng3.hex (C2.5),
      ng/rtl/rom/schlitz_ton.hex = ton_fest (Naht §2.1).
  K16 Mutanten auf den Wegen der Töne (ng_ofdm_tx, ng_tx_ctl, ng_tx_top).
  run_tx_top.py --teil 6   K15, Läufe ton_* mit K13, K14                  gemessen 149 s (8 Läufe zu 10–33 s)
  run_tx_top.py --teil 7   Mutanten K16 0–8                               gemessen 160 s
  run_tx_top.py --teil 8   Mutanten K16 9–17                              gemessen 181 s
  (C2.14, 2026-11-28, mit dem C2-RTL: teil1 118 s, teil2 75 s, teil3 314 s, teil4 120 s, teil5 135 s)
Szenario-Schlüssel (nur dieser Prüfstand; vor dem Aufruf von rahmen_fest entfernt, c1_szenario): ton_cfg (NG_CFG[6]),
  ton_pruef (Lauf mit Tonprüfungen), ton_log (UE_TON am Anfang jedes Blocks lesen, LOG-Kennung 100 + K), ton_qok =
  [(Sendeposition, Schlitz, sf)] (q_ok_stb-Liste), tafel "ng3"; je Unterrahmen ton_art = (art D0 … D3) in ue_dlctrl[7:0]
  und ton_reg = UE_TON-Wert, den die Software in Block K schreibt.
Entscheidung C2.8: Der Sollstrom der Töne kommt hier aus rahmen_fest (Stand C1) + ton_fest, nicht aus dem Tonteil, den
  C2.6 gleichzeitig in rahmen_fest einbaut (dessen Szenario-Schlüssel waren beim Schreiben nicht bekannt). Ist er da,
  lohnt der Gegenvergleich beider Sollströme (Bauspur).
Abgleich C2.14 (Bauspur, ng/fpga/c2_naht.md §13 Nr. 2): Verbindliches Modell der Läufe ton_* ist jetzt rahmen_fest MIT
  seinem Tonteil (C2.6). rf_ton_sz() bildet die Stimuli dieses Prüfstands auf dessen Schlüssel ab: sw_en, ton_en
  (= NG_CFG[6]), tafel "ng3", ue_ton = 0 (Rücksetzwert), teil[K]["dl"] = ton_art für jeden Unterrahmen 1 … kend (die
  Liste +dl spielt jedes K, auch ohne Zuteilung), teil[K]["ue_ton"] = ton_reg (Block K, nicht K = 4: dort setzt die
  Software nur die Epoche), q_ok als absolute Sendeposition unter teil[K']["q_ok"][Schlitz] mit K' ≡ sf (mod 8) – K'
  bestimmt im Modell nur q_ok_sf. ENTSCHEIDUNG: Ereignis A liegt im Modell bei _pos(K − 1, 36), im Prüfstand bei
  _pos(K − 1, 32) + Vorlauf (rx DL K/2), der Schreibzugriff auf UE_TON im Modell bei _pos(K, 0) − 70 − PTT.lead, im
  Prüfstand gleich nach dem Ereignis A; zwischen beiden Lagen liegt weder ein Punkt P/B noch ein q_ok (rf_ton_sz prüft
  das mit assert), die Reihenfolge der Ereignisse ist also in beiden gleich. Der Abtaststrom (K13 „Abtaststrom“,
  „Merker, PTT“), die Aufträge und Fehlerpulse werden gegen rahmen_fest mit Tonteil verglichen; die Tonsignale je
  Lauf zusätzlich gegen rahmen_fest.toene/t2_akt/cnt_ton_tx (neuer Prüfpunkt), und der bisherige Sollwertweg
  (rahmen_fest Stand C1 + ton_fest, ton_ablauf/ton_strom) bleibt als Gegenmodell: Gegenvergleich beider Sollströme und
  Regelfolgen je Lauf (neuer Prüfpunkt). Neu sind die Läufe ton_e_390 und ton_b_390 (Pläne von ton_e/ton_b im Raster
  390/391: T2, ue_t2_akt, 1 … 5 Töne, alle Quittungsarten auch dort) und die gemessenen Zeitlagen (PTT vor dem
  Tonsymbol, Punkt P und Annahme des Auftrags Typ 13 vor dem Sendebeginn in Takten, ue_t2_akt gegen das SREF-Ereignis).

Stand C3 (Arbeitspaket C3.10 schreibt die Quellen, C3.12 lässt sie laufen; ng/fpga/c3_naht.md §1 Nr. 4/5, §2.1–§2.3, §7,
§15): Kodierauftrag kind 7 „Block“ mit den Kanälen Systemblock (BS, DL-SF0 49 … 58) und Anfrage (UE, UL-SF0 53 … 57),
Tafel symtab_ng4 (= symtab_ng3 mit den 25 Worten der Naht §2.1, über das Fenster SYMTAB geladen), sw_en = 1, ton_en = 0.
K1–K16 bleiben unverändert (475 Prüfpunkte, Schritte 1–8); neu:
  K17 je Lauf sb_* / ra_*: alle Vergleiche von K4 (und K9–K11 über pruefe_sw) gegen den Sollstrom modell_c3, dazu: Coder
      kind 7 (Schreibfolge Bitspeicher[10240 + j] = Ring[j mod L], done_len = E, Takte = 1 + E + R, done vor der
      Auswertung des ersten Blocksymbols), Symbol-Aufträge von Referenz und Blocksymbolen (send, cells, Typ, Art),
      cnt_sb_tx (BS: Zahl, Lage im Symbol 57), ue_ra_done je Anfrage (UE), ue_u1_akt (UE: Flanken = Sendeentscheidung U1,
      Anstieg 205 + Vorlauf Abtastwerte vor DL-SF0/49 in Empfangslage, Naht §4.1).
  K18 Prüfvektoren der Naht §15 (ohne RTL): Nutzbits, Blöcke (CRC16/CRC8), Ringe T3 des Systemblocks, der Anfrage und der
      Steuerworte mit tbv_fest gerechnet = Naht; Tafeln perm_K (§10 Nr. 5) und ihre Prüfsummen (§15 Nr. 4); Registerwerte
      SW_TAB0 und 0x084 (§15 Nr. 5); Takte des Auftrags kind 7 (§7: 811 / 362, AL3 mit L = 108: 272).
  K19 Tafel symtab_ng4 = symtab_ng3 mit genau den 25 Worten der Naht §2.1 (alte Werte wie dort); liegt
      ng/rtl/rom/symtab_ng4.hex (C3.4) schon vor, wird sie verglichen, sonst nur vermerkt.
  K20 Mutanten auf den Wegen von kind 7, Systemblock, Anfrage, ue_u1_akt, cnt_sb_tx (ng_tx_coder, ng_tx_ctl, ng_tx_top,
      ng_ofdm_tx); je Mutante eigene Läufe (zuerst der empfindlichste).
  run_tx_top.py --teil 9    K18, K19, Läufe sb_* (BS) mit K17           gemessen 68 s
  run_tx_top.py --teil 10   Läufe ra_* (UE) mit K17                      gemessen 51 s
  run_tx_top.py --teil 11/12/13  Mutanten K20 0–6 / 7–14 / 15–21         gemessen 163 / 175 / 160 s
  (C3.12, 2026-11-29, mit dem C3-RTL: teil1 110 s, teil2 76 s, teil3 323 s, teil4 125 s, teil5 134 s, teil6 155 s,
  teil7 165 s, teil8 183 s; höchster Speicher eines Schritts 260 MB)
Abgleich C3.12 (Bauspur): Neben modell_c3 prüft jeder Lauf sb_*/ra_* das RTL jetzt auch unmittelbar gegen rahmen_fest mit
  dessen C3-Teil (C3.4; rf_c3, pruefe_rf_c3: Abtaststrom, Merker, PTT, Aufträge, Fehlerpulse, Takte kind 7, cnt_sb_tx,
  ue_u1_akt) – Plan §5.3 Zeile C3.12 „Sendestrom mit Systemblock und Anfrage = rahmen_fest“. vergleich_c2.py fährt die
  Läufe der Schritte 1, 2, 6 zusätzlich mit dem RTL des Stands C2 und vergleicht die Mitschriften Takt für Takt (kein
  Prüfpunkt, Ergebnis im Abschluss).
Sollwerte C3 (modell_c3): rahmen_fest (Stand C2) bekommt die Tafel symtab_ng4 mit LEER an den Einträgen Art 2/3
  (rf.SYMTAB3 wird für den Aufruf ersetzt) und rechnet daraus den Strom ohne die neuen Kanäle; am UE spielt sz["ra"] die
  Präambeln S0A/S0B/S1 des Bursts. Darauf setzt modell_c3 nach c3_naht.md §2.2, §2.3, §7 die Referenz und die
  Blocksymbole (Zelle c des Blocksymbols n = Sendebit 80n + 2c (I), 80n + 2c + 1 (Q), Sendebit j = Ring[j mod L],
  Pilotzeile n, IFFT und Fenster W1 wie rahmen_fest.ng_symbol / schlitz_fest), summiert mit der alten Spur, rechnet G33,
  tx_first und PTT neu und ersetzt die Coder-Aufträge (BS: + (7, 0, 0, 0, 2) an q 49, ohne den Sync-Info-Auftrag, den
  rahmen_fest für jeden Unterrahmen 0 annimmt; UE: (5, …) an q 50 → (7, 0, 0, 0, 3) an q 53). Das ist der Weg von C2.8
  (rahmen_fest + eigener Teil), bis C3.4 rahmen_fest um Systemblock und Anfrage erweitert; dann sollte die Bauspur
  gegen beide vergleichen. FESTLEGUNGEN (wie ng_tx_ctl.v Kopf C3): Systemblock aktiv = en ∧ COMMIT ∧ sb_valid
  (Referenz und 9 Blocksymbole mit Piloten), Zellen und Auftrag nur mit sb_l ≠ 0; inaktiv: die zehn Symbole werden
  nicht gesendet. Anfrage = Teil des Bursts (Präambeln, Referenz, 4 Blocksymbole), Auftrag kind 7 immer, Zellen nur mit
  L ≠ 0. Nicht nachgebildet (Abbruch mit Meldung): verspäteter Auftrag kind 7, Flush oder zurückgezogener Auftrag an
  einem Blocksymbol.
Szenario-Schlüssel C3 (nur dieser Prüfstand): c3 = 1 (Sollwerte modell_c3), tafel "ng4"; BS teil[K]["sb"] =
  dict(valid, l, ring) (Ringbytes für TXMEM Schlitz 2 ab Byte 448; SW_TAB<p>[12] = valid, [31:24] = l), Steuerworte mit
  T3-Ringen (sw_t3, ring_l 108); UE sz["ra3"] = {K: dict(l, ring)} (TXMEM Parität 0, Schlitz 3 ab Byte 448, dann
  UE_RACH = 0x10000 | l).
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NG = os.path.abspath(os.path.join(HERE, "..", ".."))
WURZEL = os.path.abspath(os.path.join(NG, ".."))
FN = os.path.join(WURZEL, "fpga_ng")
RTL = os.path.join(NG, "rtl")
FRTL = os.path.join(FN, "rtl")
B = os.path.join(HERE, "build")
LOG = os.path.join(B, "log")
LAUF = os.path.join(B, "lauf")
ERG = os.path.join(B, "erg")                    # C1: Ergebnisse der Schritte (teil1 … teil4)
ERGEBNIS = os.path.join(HERE, "ergebnis.txt")
TB = os.path.join(HERE, "tb_tx_top.v")
COMMON = os.path.join(FN, "tb", "common")
AUFRUF = ("systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_top <schritt>, "
          "Schritte teil1 … teil13, abschluss (je einzeln; C1: 1–5, C2: 6–8, C3: 9–13)")
AUFRUF_SYNTH = "systemd-run --user --scope --quiet --collect --slice=hnap.slice -- make -C ng/tb/tx_top synth"
SYN_A = "Synthese"
SYN_E = "Ende Synthese"
JOBS = 4
EINBAU = ["ng_tx_coder", "ng_tx_ctl", "ng_tx_top", "ng_axil_regs", "ng_usertab", "ng_core", "ng_top"]
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(NG, "sim"))
import rahmen_fest as rf          # noqa: E402
import stufen                     # noqa: E402
import schlitz_fest as sf         # noqa: E402  (C2: IFFT, Fenster, G33 der Tonsymbole)
try:                              # C2: ton_zellen, quittungsmaske, Tafeln; ein Fehler dort trifft nur die Schritte 6–8
    import ton_fest as tf         # noqa: E402
except Exception as _e:           # noqa: BLE001
    tf = None
    print("run_tx_top: ton_fest nicht ladbar (%r) - Schritte 6-8 scheitern mit K0" % (_e,), flush=True)
try:                              # C3: T3-Kodierer und Ringe (tbv_fest); ein Fehler dort trifft nur die Schritte 9–13
    import tbv_fest as tv         # noqa: E402
except Exception as _e:           # noqa: BLE001
    tv = None
    print("run_tx_top: tbv_fest nicht ladbar (%r) - Schritte 9-13 scheitern mit K0" % (_e,), flush=True)

pruef = []


def merke(k, name, ok, wert=""):
    pruef.append((k, name, bool(ok), str(wert)))
    print("%-4s %-62s %s %s" % (k, name, "OK  " if ok else "FAIL", wert), flush=True)


def lauf(cmd, log, cwd=None, timeout=1800, env=None):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, env=env)
        rc, aus = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        rc, aus = 124, (e.stdout or b"") + b"\nZEITGRENZE\n"
    with open(log, "wb") as f:
        f.write(aus)
    return rc, aus.decode("utf-8", "replace"), time.time() - t0


# ---------------------------------------------------------------------------------------------------- Software
A_CTRL, A_ROLE, A_COMPAT, A_SCHED = 0x010, 0x014, 0x01C, 0x074
A_IRQ_ENABLE, A_ERR_STATUS = 0x044, 0x048
A_EPOCH_LO, A_EPOCH_HI = 0x060, 0x064
A_PTT, A_UE_RACH, A_BS_SYNCINFO = 0x078, 0x084, 0x088
A_ASSIGN_LO = (0x090, 0x098)
A_ASSIGN_HI = (0x094, 0x09C)
A_TX_DESC = (0x0A0, 0x0A4)
A_UE_ULCTRL, A_COMMIT = 0x0A8, 0x0AC
A_CNT_LATE, A_CNT_TX_SAT = 0x128, 0x138
A_NG_CFG = 0x150
A_TXMEM = 0x02000
A_SW_TAB = (0x1B0, 0x1B4)                       # C1: SW_TAB<p> (ng_regs.yaml)
A_SYMTAB = 0x01000                              # C1: Fenster SYMTAB, Wort a an 0x1000 + 4·a
A_UL_OFFSET, A_TA = 0x06C, 0x070                # C1: Vorlauf des UE-Senders (UL_OFFSET_SMP + TIMING_ADVANCE)
ERR_BUDGET, ERR_TX_SAT = 1 << 7, 1 << 4         # C1: ERR_STATUS.budget, .tx_sat
OP_AXW, OP_WAIT, OP_LOG, OP_BLK, OP_ENDINIT, OP_ENDB = 1, 2, 3, 11, 12, 14
A_UE_TON = 0x1E0                                # C2: UE_TON (c2_naht.md §6)
M_UE_TON = 0x3F33                               # C2: Schreibmaske UE_TON
TAG_UE_TON = 100                                # C2: LOG-Kennung 100 + K (UE_TON am Anfang von Block K)
TON_SYM = (14, 30)                              # C2: UL-Symbol von T1, T2
QART_NAME = ("E", "B", "F", "aus")              # C2: UE_TON[5:4]
DL_ENDE = (17, 32, 47, 62)                      # C2: letztes DL-Symbol von D0 … D3 (symtab_ng2)
# C2: symtab_ng3 (c2_naht.md §1 Nr. 2) = symtab_ng2 mit genau vier geänderten Worten: Tafel T = 2 (UL), 3 (UL-SF0),
#     Symbol 14 0x000 -> 0xD0C (T1: Typ 13, slot 0, first, last), Symbol 30 0x83C -> 0xD4C (T2: Typ 13, slot 1)
SYMTAB3_AENDERUNG = {(t_, q_): (alt_, neu_) for t_ in (2, 3)
                     for q_, alt_, neu_ in ((14, 0x000, 0xD0C), (30, 0x83C, 0xD4C))}
SYMTAB3 = list(rf.SYMTAB2)
for (_t, _q), (_a, _n) in SYMTAB3_AENDERUNG.items():
    SYMTAB3[_t * 64 + _q] = _n

# C3: symtab_ng4 (c3_naht.md §2.1) = symtab_ng3 mit genau 25 geänderten Worten {(Tafel T, Symbol): (alt, neu)};
#     T = 0 DL, 1 DL-SF0, 2 UL, 3 UL-SF0 (Adresse T·64 + Symbol)
SYMTAB4_AENDERUNG = {}
for _t in (0, 1):
    for _q, _a in ((18, 0x160), (33, 0x1A0), (48, 0x1E0)):
        SYMTAB4_AENDERUNG[(_t, _q)] = (_a, 0x000)                  # alte NUR_PILOT -> LEER
SYMTAB4_AENDERUNG[(1, 49)] = (0x0C0, 0xB0A)                        # Referenz des Systemblocks: Typ 11, first, Art 2
for _q in range(50, 58):
    SYMTAB4_AENDERUNG[(1, _q)] = (0x1E0 if _q % 2 == 0 else 0x0C0, 0xC02)   # Blocksymbol 0 … 7: Typ 12, Art 2
SYMTAB4_AENDERUNG[(1, 58)] = (0x1E0, 0xC06)                        # Blocksymbol 8: Typ 12, last, Art 2
SYMTAB4_AENDERUNG[(1, 62)] = (0x72C, 0x000)                        # SYNCINFO -> LEER
for _t in (2, 3):
    SYMTAB4_AENDERUNG[(_t, 32)] = (0x87C, 0x000)                   # ULCTRL 1 -> LEER
SYMTAB4_AENDERUNG[(3, 53)] = (0x92C, 0xB0B)                        # Referenz der Anfrage: Typ 11, first, Art 3
for _q, _a in ((54, 0xA04), (55, 0x020), (56, 0x000)):
    SYMTAB4_AENDERUNG[(3, _q)] = (_a, 0xC03)                       # Blocksymbol 0, 1, 2: Typ 12, Art 3
SYMTAB4_AENDERUNG[(3, 57)] = (0x020, 0xC07)                        # Blocksymbol 3: Typ 12, last, Art 3
SYMTAB4_AENDERUNG[(3, 58)] = (0x000, 0xA04)                        # PTT_MARK mit last
SYMTAB4 = list(SYMTAB3)
for (_t, _q), (_a, _n) in SYMTAB4_AENDERUNG.items():
    SYMTAB4[_t * 64 + _q] = _n
# C3: Grundtafeln für rahmen_fest (Stand C2): Einträge mit Art 2/3 als LEER (die Blocksymbole setzt modell_c3 ein) bzw.
#     für sw_en = 0 alle Einträge mit Art != 0 als LEER (so maskiert ng_tx_ctl)
SYMTAB4_BASIS = [0 if (w & 3) >= 2 else w for w in SYMTAB4]
SYMTAB4_ART0 = [0 if (w & 3) != 0 else w for w in SYMTAB4]
# C4.9: symtab_ng5 (c4_naht.md §2.1) = symtab_ng4 mit genau 2 Worten: UL und UL-SF0 32 0x000 -> 0xE0C (Sondierung:
#       Typ 14, slot 0, first, last, Art 0); für die Modelle bleibt UL 32 LEER (SYMTAB4_BASIS), modell_c3 setzt es ein
SOND_SYM = 32
SYMTAB5_AENDERUNG = {(2, SOND_SYM): (0x000, 0xE0C), (3, SOND_SYM): (0x000, 0xE0C)}
SYMTAB5 = list(SYMTAB4)
for (_t, _q), (_a, _n) in SYMTAB5_AENDERUNG.items():
    SYMTAB5[_t * 64 + _q] = _n
UE_TON_SOND = 1 << 2                            # C4.9: UE_TON.sond (ng_regs.yaml, rwhc)
UE_TON_SOND_ST = 1 << 30                        # C4.9: UE_TON.sond_st (ro)
K_BLOCK = 7                                     # C3: Coder-Auftrag "Block" (c3_naht.md §7)
BLK_BASIS = 10240                               # C3: Bitspeicher der Blockarten (ng_tx_coder)
BLK = {"SB": dict(q0=49, n=9, e=720, slot=2, art=2, k=64),        # C3: Systemblock (BS), Anfrage (UE): Referenz q0,
       "RA": dict(q0=53, n=4, e=320, slot=3, art=3, k=34)}        #     n Blocksymbole, E Sendebit, Schlitz, Art, K
SW_RING_T3 = 108                                # C3: Ringlänge der Steuerworte mit T3
SB_RING_ADR = 0x5C0                             # C3: TXMEM-Fensteroffset Schlitz 2 ab Byte 448 (Parität p: + p·0x800)
RA_RING_ADR = 0x7C0                             # C3: TXMEM Parität 0, Schlitz 3 ab Byte 448
U1_SYM = (15, 28)                               # C3: Referenz und letztes Symbol von U1 (UL)
# C3: Prüfvektoren der Naht §15 (Nr. 1–3), Ringbytes wie im TXMEM
VEK_SW = [dict(n=0x8A153, kennung=0x1234, block=0x8A153FF4C, ring="a9 52 de f8 37 1b ee cc 1c 61 7a 89 69 03"),
          dict(n=0x48C24, kennung=0xFFFE, block=0x48C24192D, ring="ad 09 f4 75 0c 00 29 b7 6c c7 a3 1d 8b 09"),
          dict(n=0x3CA70, kennung=0x1234, block=0x3CA70CC6C, ring="85 4a 38 55 a5 90 7f c7 3e b7 1d 65 c9 0b")]
VEK_SB = [dict(felder=(0x5A, 1, 10, 22, 1, 0, 0, 1), n=0x5A0129642000, crc=0xD9B3, block=0x5A0129642000D9B3,
               ring="dc 42 5b 5e 69 56 59 c4 84 c7 8c 19 3d 1a 12 cd 97 48 c1 9d ef db c6 82"),
          dict(felder=(0xFF, 0xA5, 63, 0, 3, 7, 1, 0), n=0xFFA5FC0FC000, crc=0xB796, block=0xFFA5FC0FC000B796,
               ring="81 44 51 db de 5a 91 99 4c 9e df 0f 99 41 41 43 08 84 d6 c7 1c d9 44 d3")]
VEK_RA = [dict(kennung=0xABCDEF, anlass=0, n=0x2AF37BC, crc=0xCD, block=0x2AF37BCCD,
               ring="3e 6d ae 72 e6 34 d1 72 1e 0c 39 ed 3b"),
          dict(kennung=0x000001, anlass=1, n=0x0000005, crc=0x5A, block=0x00000055A,
               ring="21 88 12 03 80 22 0c 0c 8d 02 18 21 05")]
# C3: Kodebit -> Ringplatz, Strom 0 (c3_naht.md §10 Nr. 5) und Prüfsummen über alle 3K Kodebit (§15 Nr. 4)
VEK_PERM = {36: (25, 7, 34, 16, 18, 0, 27, 9, 22, 4, 31, 13, 20, 2, 29, 11, 24, 6, 33, 15, 19, 1, 28, 10, 23, 5, 32, 14,
                 21, 3, 30, 12, 26, 8, 35, 17),
            64: (32, 0, 48, 16, 40, 8, 56, 24, 36, 4, 52, 20, 44, 12, 60, 28, 34, 2, 50, 18, 42, 10, 58, 26, 38, 6, 54,
                 22, 46, 14, 62, 30, 33, 1, 49, 17, 41, 9, 57, 25, 37, 5, 53, 21, 45, 13, 61, 29, 35, 3, 51, 19, 43, 11,
                 59, 27, 39, 7, 55, 23, 47, 15, 63, 31),
            34: (32, 15, 17, 0, 25, 8, 21, 4, 29, 12, 19, 2, 27, 10, 23, 6, 31, 14, 18, 1, 26, 9, 22, 5, 30, 13, 20, 3,
                 28, 11, 24, 7, 33, 16)}
VEK_PERM_SUMME = {36: 15759, 64: 6621, 34: 16758}


class Ops:
    def __init__(self):
        self.w = []

    def axw(self, a, d):
        self.w += [(OP_AXW << 28) | a, d & 0xFFFFFFFF]

    def log(self, tag, a):
        self.w.append((OP_LOG << 28) | (tag << 20) | a)

    def blk(self, k):
        self.w.append((OP_BLK << 28) | k)

    def endb(self):
        self.w.append(OP_ENDB << 28)

    def endinit(self):
        self.w.append(OP_ENDINIT << 28)

    def schreibe(self, fn):
        self.w.append(0)
        assert len(self.w) < 131072
        with open(fn, "w") as f:
            f.write("".join("%08x\n" % v for v in self.w))


def txmem(ops, p, slot, data):
    """wie pl_write_txmem (fpga_ng/sw/pl_common.c:145-153): 32-bit-Worte, Byte 0 unten, letztes Wort aufgefüllt"""
    for w in range(0, len(data), 4):
        ops.axw(A_TXMEM + p * 0x800 + slot * 0x200 + w, sum(b << (8 * i) for i, b in enumerate(data[w:w + 4])))


def desc_wort(desc):
    """TX_DESC je Slot {valid, stufe[3:0], rv[1:0], 0} (fpga_ng/sw/phy_pl.h:62-65)"""
    return sum(((v << 7) | (st << 3) | (rv << 1)) << (8 * s) for s, (v, st, rv) in desc.items())


def ng_cfg(sz):
    # C1: Bit 4 sw_en (sw_cfg: Schalter in NG_CFG; ohne Angabe wie das Modell, sw_en); C2: Bit 6 ton_en (ton_cfg)
    return (2 | (sz.get("win_en", 1) << 8) | (sz.get("lp_en", 1) << 9) | (sz.get("sw_cfg", sz.get("sw_en", 0)) << 4) |
            (sz.get("ton_cfg", 0) << 6))


def sched(sz):
    return 40 | (sz.get("latch_lead", 2) << 8) | (136 << 16)


def symtab_laden(ops, sz):
    """C1: Symboltafel symtab_ng2 über das Fenster SYMTAB laden (wie die Software, pl_common.c), vor CTRL;
    C2: ebenso symtab_ng3 (tafel "ng3")"""
    if sz.get("tafel") in ("ng2", "ng3", "ng4", "ng5"):           # C3: + symtab_ng4; C4.9: + symtab_ng5
        for a, w in enumerate({"ng2": rf.SYMTAB2, "ng3": SYMTAB3, "ng4": SYMTAB4, "ng5": SYMTAB5}[sz["tafel"]]):
            ops.axw(A_SYMTAB + 4 * a, w)


def sw_tab_wert(tr):
    """C1: SW_TAB<p> wie pl_sw_tab_wert (fpga_ng/sw/pl_common.c): ring_l auf das 7-bit-Feld [22:16] geschnitten,
    Eintrag k gültig = nicht None, {valid, kand} in [4k+3:4k]"""
    w = (int(tr.get("ring_l", rf.SW_RING)) << 16) & 0x007F0000
    for k, x in enumerate((tr.get("sw") or [])[:3]):
        if x is not None:
            kand, _ = rf._sw_eintrag(x)
            w |= (8 | (kand & 7)) << (4 * k)
    sb = tr.get("sb")
    if sb is not None:                           # C3: [12] sb_valid, [31:24] sb_l (c3_naht.md §9, pl_sw_tab_wert_c3)
        w |= ((int(sb.get("l", 192)) & 0xFF) << 24) | ((1 if sb.get("valid", 1) else 0) << 12)
    return w


def sw_schreiben(ops, sz, tr, p):
    """C1: Ringe (TXMEM Schlitz 3 ab Byte 448 + 16·k, pl_write_ring) und SW_TAB<p> (immer) vor TX_DESC/COMMIT;
    C3: dazu der Ring des Systemblocks (TXMEM Schlitz 2 ab Byte 448, pl_write_sb_ring) vor SW_TAB"""
    if not sz.get("sw_ops"):
        return
    for k, x in enumerate((tr.get("sw") or [])[:3]):
        if x is not None:
            _, ring = rf._sw_eintrag(x)
            for w in range(4):
                ops.axw(A_TXMEM + p * 0x800 + 0x7C0 + 0x10 * k + 4 * w,
                        sum(ring[4 * w + i] << (8 * i) for i in range(4)))
    if tr.get("sb") is not None:                 # C3
        ring = list(tr["sb"]["ring"])
        for w in range((len(ring) + 3) // 4):
            ops.axw(A_TXMEM + p * 0x800 + SB_RING_ADR + 4 * w,
                    sum((ring[4 * w + i] if 4 * w + i < len(ring) else 0) << (8 * i) for i in range(4)))
    ops.axw(A_SW_TAB[p], sw_tab_wert(tr))


def ops_bs(sz, kend):
    ops = Ops()
    ops.axw(A_ROLE, 0)
    ops.axw(A_BS_SYNCINFO, sz.get("syncinfo", 0x8080))
    ops.axw(A_COMPAT, 0)
    ops.axw(A_PTT, 0)
    ops.axw(A_NG_CFG, ng_cfg(sz))
    ops.axw(A_SCHED, sched(sz))
    symtab_laden(ops, sz)                        # C1
    ops.axw(A_IRQ_ENABLE, 0xC1)                  # SF_TICK, LATE, ERR
    ops.axw(A_CTRL, 0x002)                       # tb_run, tx_enable = 0
    ops.endinit()
    for k in range(sz["k_start"], kend):
        tr = sz["teil"].get(k)
        ops.blk(k)
        if k == sz["k_start"]:
            ops.axw(A_CTRL, 0x006)               # tx_enable vor dem ersten COMMIT
        if tr is not None:
            p = k % 2
            for s, data in sorted(tr.get("nutz", {}).items()):
                txmem(ops, p, s, data)
            sw_schreiben(ops, sz, tr, p)         # C1
            a = tr.get("assign", [0] * 10)
            v = sum(x << (4 * i) for i, x in enumerate(a))
            ops.axw(A_ASSIGN_LO[p], v & 0xFFFFFFFF)
            ops.axw(A_ASSIGN_HI[p], v >> 32)
            ops.axw(A_TX_DESC[p], desc_wort(tr.get("desc", {})))
            if tr.get("commit", True):
                ops.axw(A_COMMIT, 1 << p)
        ops.endb()
    ops.blk(kend)
    ops.log(1, A_CNT_LATE)
    ops.log(2, A_CNT_TX_SAT)
    if sz.get("sw_ops"):
        ops.log(3, A_ERR_STATUS)                 # C1
    ops.endb()
    return ops


def ops_ue(sz, kend):
    ops = Ops()
    ops.axw(A_ROLE, 3)
    ops.axw(A_COMPAT, 0)
    ops.axw(A_PTT, sz["ptt_lead"] | (sz["ptt_tail"] << 12))
    ops.axw(A_NG_CFG, ng_cfg(sz))
    ops.axw(A_SCHED, sched(sz))
    if sz.get("vorlauf"):                        # C1: UL_OFFSET_SMP, TIMING_ADVANCE
        ops.axw(A_UL_OFFSET, sz["vorlauf"][0])
        ops.axw(A_TA, sz["vorlauf"][1])
    symtab_laden(ops, sz)                        # C1
    ops.axw(A_IRQ_ENABLE, 0xC4)                  # DLCTRL, LATE, ERR
    ops.axw(A_CTRL, 0x006)
    ops.endinit()
    dl = []
    for k in range(1, kend + 1):
        tr = sz["teil"].get(k)
        ul = tr.get("ul", 0) if tr else 0
        uc = tr.get("uc", 0) if tr else 0
        crc = tr.get("crc", 1) if tr else 1
        art = sum((a & 3) << (2 * q) for q, a in enumerate(tr.get("ton_art", ()))) if tr else 0     # C2: [7:0]
        dl.append((k, ((k % 8) << 24) | (crc << 16) | (uc << 12) | (ul << 8) | art))
        if k == 4:
            ops.blk(4)                           # Epoche: RX (sf 0, sym 62, smp 0) bei t_abs (wie ap22_prep.epoch_ops)
            ops.axw(A_EPOCH_LO, 34816 + 62 * 68 + 13)
            ops.axw(A_EPOCH_HI, 0)
            ops.endb()
            continue
        if tr is None and k not in sz.get("ra", {}) and k not in sz.get("ra3", {}):     # C3: + ra3
            continue
        ops.blk(k)
        p = k % 2
        if tr is not None and sz.get("ton_log"):        # C2: UE_TON lesen, bevor dieser Block es schreibt
            ops.log(TAG_UE_TON + k, A_UE_TON)
        if tr is not None and tr.get("ton_reg") is not None:
            ops.axw(A_UE_TON, tr["ton_reg"])            # C2: UE_TON wie pl_write_ue_ton
        if tr is not None:
            for s, data in sorted(tr.get("nutz", {}).items()):
                txmem(ops, p, s, data)
            ops.axw(A_TX_DESC[p], desc_wort(tr.get("desc", {})))
            u = tr.get("ulctrl")
            if u is not None:
                b = u[3]
                ops.axw(A_UE_ULCTRL, b[0] | (b[1] << 8) | (b[2] << 16) | (u[0] << 24) | (u[1] << 25) | (u[2] << 26))
        if k in sz.get("ra", {}):
            ruid, rtry = sz["ra"][k]
            ops.axw(A_UE_RACH, ruid | (rtry << 8) | (1 << 16))
        if k in sz.get("ra3", {}):                      # C3: Ring der Anfrage, dann 0x084 = {send, ring_l} (Naht §2.3)
            ring = list(sz["ra3"][k]["ring"])[:16]
            ring += [0] * (16 - len(ring))
            for w in range(4):
                ops.axw(A_TXMEM + RA_RING_ADR + 4 * w, sum(ring[4 * w + i] << (8 * i) for i in range(4)))
            ops.axw(A_UE_RACH, ra_reg_wert(sz["ra3"][k].get("l", 102)))
        if tr is not None and tr.get("commit", True):
            ops.axw(A_COMMIT, 1 << p)
        ops.endb()
    return ops, dl


# ---------------------------------------------------------------------------------------------------- Szenarien
def nutz(stufe, n, rng):
    """Nutzbytes: gerade n Prüfmuster der Software (pl_ng_muster), ungerade Zufall"""
    return rf.muster(stufe, 0x1000 + n) if n % 2 == 0 else rf.zufall(stufe, rng)


def nullen(stufe):
    """Nutzlast nur aus Nullbytes: Kodewort 0, alle Zellen gleich (QPSK: Spitze x[0] über s16 -> Sättigung)"""
    return [0] * (stufen.groessen(stufe)[1] // 8)


def bs_basis(**kw):
    sz = dict(rolle="bs", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=8, syncinfo=0x5A3C, teil={})
    sz.update(kw)
    return sz


def bs_teil(k, stufen_je_slot, rng, zaehler, rv=None, commit=True, ungueltig=()):
    """Unterrahmen k: Slot s mit Stufe stufen_je_slot[s] (None = kein Deskriptor); ungueltig: Slots mit valid = 1,
    Stufe 15 (Deskriptor ungültig)"""
    desc, nz = {}, {}
    for s, st in enumerate(stufen_je_slot):
        if k % 8 == 0 and s == 3:
            continue
        if s in ungueltig:
            desc[s] = (1, 15, 0)
            continue
        if st is None:
            continue
        r = (rv or {}).get(s, 0)
        desc[s] = (1, st, r)
        nz[s] = nutz(st, zaehler[0], rng)
        zaehler[0] += 1
    a = [int(v) for v in rng.integers(0, 16, 10)]
    return dict(commit=commit, assign=a, desc=desc, nutz=nz)


def szenarien():
    rng = np.random.default_rng(20261127)
    z = [0]
    L = []
    # (a) alle 15 Stufen, alle vier Schlitze, beide Bänke und Paritäten, mit und ohne Sync-Symbole, rv 0-3
    sz = bs_basis()
    folge = [(k, s) for k in range(8, 17) for s in range(4) if not (k % 8 == 0 and s == 3)]
    for i, (k, s) in enumerate(folge):
        tr = sz["teil"].setdefault(k, dict(commit=True, assign=[int(v) for v in rng.integers(0, 16, 10)], desc={}, nutz={}))
        st = (i * 7) % 15
        tr["desc"][s] = (1, st, (i // 5) % 4 if i % 3 == 0 else 0)
        tr["nutz"][s] = nutz(st, z[0], rng) if (k, s) != (12, 0) else nullen(st)
        z[0] += 1
    L.append(dict(name="dl_voll", sz=sz, kend=17, mode=0, k_von=0))
    # (b) leere Schlitze, ungültige Deskriptoren, fehlendes COMMIT
    sz = bs_basis()
    sz["teil"][8] = bs_teil(8, [None, 5, 9, None], rng, z, ungueltig=(1,))
    sz["teil"][9] = bs_teil(9, [2, 12, 4, 7], rng, z, commit=False)
    sz["teil"][10] = bs_teil(10, [3, 11, None, 1], rng, z, rv={3: 3}, ungueltig=(0,))
    sz["teil"][11] = bs_teil(11, [None, None, None, None], rng, z)
    sz["teil"][12] = bs_teil(12, [14, 6, 10, 13], rng, z)
    L.append(dict(name="dl_leer", sz=sz, kend=13, mode=0, k_von=0))
    L.append(dict(name="dl_pace", sz=sz, kend=13, mode=0, k_von=0, pace=1, seed=5))
    # (d) Schalter win_en / txlp_en (1/1 in dl_voll)
    for w, lp in ((0, 0), (1, 0), (0, 1)):
        sz = bs_basis(win_en=w, lp_en=lp)
        sz["teil"][8] = bs_teil(8, [1, 8, 12, None], rng, z)
        sz["teil"][9] = bs_teil(9, [14, 0, 5, 9], rng, z, rv={2: 1})
        sz["teil"][9]["nutz"][1] = nullen(0)         # Nullnutzlast QPSK: Sättigungen im NG-Sender
        sz["teil"][10] = bs_teil(10, [None, 13, 2, 11], rng, z)
        L.append(dict(name="dl_w%dl%d" % (w, lp), sz=sz, kend=11, mode=0, k_von=0))
    # (e) Frist: Stufe 14 in vier Schlitzen in Folge bei 128 Takten; Gegenprobe LATCH_LEAD = 1; 390/391 Takte
    sz = bs_basis()
    for k in (8, 9, 10):
        sz["teil"][k] = bs_teil(k, [14, 14, 14, 14], rng, z)
    L.append(dict(name="frist_128", sz=sz, kend=11, mode=0, k_von=0))
    sz = bs_basis(latch_lead=1)
    sz["teil"][8] = bs_teil(8, [14, 0, 8, None], rng, z)
    sz["teil"][9] = bs_teil(9, [14, 0, 13, 8], rng, z)
    sz["teil"][10] = bs_teil(10, [5, 14, 2, 14], rng, z)
    L.append(dict(name="frist_ll1", sz=sz, kend=11, mode=0, k_von=0))
    sz = bs_basis(cps=390)
    sz["teil"][8] = bs_teil(8, [14, 3, 9, None], rng, z)
    sz["teil"][9] = bs_teil(9, [14, 14, 14, 14], rng, z, rv={1: 2})
    sz["teil"][10] = bs_teil(10, [0, 7, None, 12], rng, z)
    L.append(dict(name="dl_390", sz=sz, kend=11, mode=1, k_von=0))
    L.append(dict(name="dl_390_128", sz=sz, kend=11, mode=0, k_von=0))
    # (f) Fehlerwege: Flush im Schlitz (Mapper liest), zurückgezogene Aufträge (mittleres und letztes Datensymbol),
    #     Flush während der Kodierung; danach muss der nächste Schlitz wieder stimmen
    sz = bs_basis()
    for k in range(8, 15):
        sz["teil"][k] = bs_teil(k, [(k * 5 + 0) % 15, (k * 5 + 7) % 15, 14, (k * 5 + 3) % 15], rng, z)
    sz["flush"] = [(9, 10), (13, 17)]
    sz["rueckzug"] = [(11, 10), (11, 32), (12, 62)]
    L.append(dict(name="fehler", sz=sz, kend=15, mode=0, k_von=0))
    # (c) Endgerät: UL-Schlitze nach Zuteilung, ULCTRL, RA-Burst, PTT (Vorlauf 68, Nachlauf 34)
    sz = dict(rolle="ue", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=6, ptt_lead=68, ptt_tail=34, teil={},
              ra={8: (0x37, 2), 16: (0xA5, 5)})

    def ue_teil(k, ul, uc, st, ulctrl=None, crc=1, commit=True, rv=None, ungueltig=(), ohne=()):
        desc, nz = {}, {}
        for s, x in enumerate(st):
            if x is None:
                continue
            if s in ungueltig:
                desc[s] = (1, 15, 0)
                continue
            if s in ohne:
                desc[s] = (0, x, 0)
                continue
            desc[s] = (1, x, (rv or {}).get(s, 0))
            nz[s] = nutz(x, z[0], rng)
            z[0] += 1
        u = None
        if ulctrl is not None:
            u = (1, ulctrl, k % 2, [int(v) for v in rng.integers(0, 256, 3)])
        return dict(commit=commit, ul=ul, uc=uc, crc=crc, desc=desc, nutz=nz, ulctrl=u)

    sz["teil"][8] = ue_teil(8, 0b0111, 0b01, [0, 6, 12, None], ulctrl=0)
    sz["teil"][9] = ue_teil(9, 0b1010, 0b10, [3, 9, 14, 5], ulctrl=1)
    sz["teil"][10] = ue_teil(10, 0b1111, 0b00, [1, 4, 8, 13], rv={2: 2, 3: 1}, ungueltig=(0,), ohne=(1,))
    sz["teil"][11] = ue_teil(11, 0b1111, 0b11, [2, 7, 10, 11], ulctrl=0, crc=0)
    sz["teil"][12] = ue_teil(12, 0b0101, 0b11, [14, None, 5, None], ulctrl=0)
    sz["teil"][13] = ue_teil(13, 0b0000, 0b00, [9, 9, 9, 9])
    sz["teil"][14] = ue_teil(14, 0b1111, 0b10, [14, 13, 12, 11], ulctrl=1)
    sz["teil"][16] = ue_teil(16, 0b0111, 0b00, [7, 0, 3, None])
    L.append(dict(name="ue", sz=sz, kend=18, mode=0, k_von=6))
    return L


# ---------------------------------------------------------------------------------------------------- C1: Szenarien
def szenarien_sw():
    """C1: Steuerbereich mit Tafel symtab_ng2 und sw_en = 1 (Sollwerte rahmen_fest mit sw_en = 1)"""
    rng = np.random.default_rng(20261128)
    z = [0x2000]
    eks = [0x2A5C, 0xFFFF, 0xFFFE, 0x713E, 0x0001]

    def wort(kand):
        """Eintrag mit echtem Steuerwort (Ring aus n, Kennung: T2 + Ratenanpassung 72, Bytes 9–15 = 0)"""
        return dict(kand=kand, n=int(rng.integers(0, 1 << 20)), kennung=eks[int(rng.integers(0, len(eks)))])

    def roh(kand):
        """Eintrag mit 16 Zufallsbytes als Ring (für L != 72: alle 128 Bit belegt)"""
        return dict(kand=kand, ring=[int(v) for v in rng.integers(0, 256, 16)])

    def teil(k, sw, ring_l=72, daten=(None, None, None, None), commit=True):
        tr = bs_teil(k, list(daten), rng, z, commit=commit)
        tr["sw"] = sw
        tr["ring_l"] = ring_l
        return tr

    L = []
    # (a) 18 Unterrahmen in Folge (Raster 128): 0 … 3 Einträge, alle fünf Kandidaten, Überdeckung, ungültige Einträge
    #     (kand 5–7, L = 0, L = 128 -> Feld 0), Längen 72, 71, 127, ohne COMMIT, ohne gültigen Eintrag, beide
    #     Paritäten, Unterrahmen 0 (K 8, 16, 24), Datenschlitze D0–D3 in Stufe 0 und 14
    sz = bs_basis(sw_en=1, tafel="ng2", sw_ops=1)
    T = sz["teil"]
    T[8] = teil(8, [wort(0)], daten=(14, 0, None, None))                         # AL1 SE0
    T[9] = teil(9, [wort(3), wort(2), None], daten=(0, 14, 0, 14))               # AL2 + AL1 SE2
    T[10] = teil(10, [wort(4)])                                                  # AL3, keine Daten
    T[11] = teil(11, [wort(1), wort(0), wort(2)], daten=(14, None, None, 0))     # drei AL1
    T[12] = teil(12, [wort(4), wort(0)], daten=(0, 14, None, None), commit=False)  # ohne COMMIT
    T[13] = teil(13, [None, None, None], daten=(None, 0, 14, None))              # kein gültiger Eintrag
    T[14] = teil(14, [wort(4), wort(1), wort(0)], daten=(None, None, 14, None))  # Überdeckung: AL3, dann SE1, SE0
    T[15] = teil(15, [wort(5), dict(wort(7)), wort(2)], daten=(0, None, None, 14))   # kand 5, 7 übergangen
    T[16] = teil(16, [wort(6), None, wort(5)], daten=(0, None, 14, None))        # nur ungültige kand: Auftrag ohne Bits
    T[17] = teil(17, [wort(0), wort(3)], ring_l=0, daten=(14, None, None, None))  # L = 0
    T[18] = teil(18, [roh(3), None, roh(2)], ring_l=71, daten=(None, 0, None, None))
    T[19] = teil(19, [roh(4)], ring_l=127, daten=(14, 14, 14, 14))
    T[20] = teil(20, [roh(0)], ring_l=128, daten=(0, 0, 0, 0))                    # 128 -> Feld 0: übergangen
    T[21] = teil(21, [dict(kand=0, n=0x8A153, kennung=0x1234), dict(kand=4, n=0x48C24, kennung=0xFFFE)],
                 daten=(14, None, 0, None))                                       # Prüfvektoren der Naht §7.2
    T[22] = teil(22, [wort(2), wort(2), None], daten=(None, None, None, 14))     # dasselbe SE: k = 1 gilt
    T[23] = teil(23, [wort(3), wort(0)], daten=(0, 14, None, None))              # AL2, SE0 von k = 1 überschrieben
    T[24] = teil(24, [None, None, wort(4)], daten=(14, 0, None, None))           # nur Eintrag 2
    T[25] = teil(25, [wort(1), wort(3)], daten=(None, None, 0, 0))               # SE1 von AL2 (k = 1) überschrieben
    L.append(dict(name="sw_a", sz=sz, kend=26, mode=0, k_von=0))
    # (b) Randlängen L = 1 und 8 (alle Zellen eines SE gleich: Sättigung im Sollstrom erwartet) und L = 127
    sz = bs_basis(sw_en=1, tafel="ng2", sw_ops=1)
    sz["teil"][8] = teil(8, [roh(4)], ring_l=1)
    sz["teil"][9] = teil(9, [roh(0), roh(1), roh(2)], ring_l=1, daten=(0, None, None, None))
    sz["teil"][10] = teil(10, [roh(3), None, roh(2)], ring_l=8)
    sz["teil"][11] = teil(11, [roh(4), roh(4), roh(4)], ring_l=127, daten=(None, None, None, 14))
    sz["teil"][12] = teil(12, [wort(4), wort(4), wort(4)])                       # längster Auftrag bei L = 72
    sz["teil"][13] = teil(13, [roh(4), roh(4), roh(4)], ring_l=1)                # längster Auftrag überhaupt
    L.append(dict(name="sw_rand", sz=sz, kend=14, mode=0, k_von=0))
    # (c) Frist: LATCH_LEAD 1 -> Auftrag kind 6 nie rechtzeitig (tx_swkill an SE0), SE nur mit Piloten, err_vec[2] je
    #     überdecktem SE; ein Eintrag ohne SE0 (kand 1, 2) übt das Verwerfen an SE0
    sz = bs_basis(sw_en=1, tafel="ng2", sw_ops=1, latch_lead=1)
    sz["teil"][8] = teil(8, [wort(1)], daten=(0, None, None, None))
    sz["teil"][9] = teil(9, [None, wort(2), None], daten=(None, 0, None, None))
    sz["teil"][10] = teil(10, [wort(4), wort(1)])
    sz["teil"][11] = teil(11, [wort(0), wort(2)], daten=(0, None, 0, None))
    L.append(dict(name="sw_ll1", sz=sz, kend=12, mode=0, k_von=0))
    # (d) Raster 390/391 und derselbe Plan im Raster 128
    sz = bs_basis(sw_en=1, tafel="ng2", sw_ops=1, cps=390)
    sz["teil"][8] = teil(8, [wort(3), None, wort(2)], daten=(14, None, 0, None))
    sz["teil"][9] = teil(9, [wort(4), wort(0)], daten=(0, 14, None, 14))
    sz["teil"][10] = teil(10, [wort(1)], ring_l=71, daten=(None, 0, 14, None))
    sz["teil"][11] = teil(11, [None, None, None], daten=(14, None, None, 0))
    L.append(dict(name="sw_390", sz=sz, kend=12, mode=1, k_von=0))
    L.append(dict(name="sw_390_128", sz=sz, kend=12, mode=0, k_von=0))
    # (e) UE mit Tafel symtab_ng2 und sw_en = 1 (UL-Tafeln unverändert): Plan des Laufs ue, Vorlauf 17 + 6
    ue = [r for r in szenarien() if r["name"] == "ue"][0]
    sz = dict(ue["sz"], sw_en=1, tafel="ng2", vorlauf=(17, 6))
    L.append(dict(ue, name="sw_ue", sz=sz))
    # (f) sw_en = 1 mit symtab_ng1 (nichts geladen): Sender wie sw_en = 0 (Modell mit sw_en = 0), Plan des Laufs dl_leer
    le = [r for r in szenarien() if r["name"] == "dl_leer"][0]
    sz = dict(le["sz"], sw_cfg=1)
    L.append(dict(le, name="sw1_tafel1", sz=sz))
    return L


def szenarien_ton():
    """C2: Tonsymbole am UE mit Tafel symtab_ng3, sw_en = ton_en = 1 (Sollwerte: rahmen_fest Stand C1 + ton_fest, Regel
    c2_naht.md §2.3/§3.2). Prüfsummen (q_ok) standardmäßig zwei Symbole nach dem Ende des DL-Schlitzes (Empfangslage),
    umgerechnet in Sendepositionen (tx = rx − 2312 + Vorlauf); D3 kommt damit nach B von T2 desselben Unterrahmens."""
    rng = np.random.default_rng(20261129)
    z = [0x3000]
    L = []

    def basis(**kw):
        sz = dict(rolle="ue", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=6, ptt_lead=68, ptt_tail=34, teil={},
                  sw_en=1, tafel="ng3", ton_cfg=1, ton_pruef=1, ton_log=1, ton_qok=[])
        sz.update(kw)
        return sz

    def teil(sz, k, art=(0, 0, 0, 0), reg=None, st=(None, None, None, None)):
        """Unterrahmen k: art je DL-Schlitz (ue_dlctrl[7:0]), UE_TON-Wert (Block k), UL-Schlitze mit Stufe"""
        desc, nz, ul = {}, {}, 0
        for s, x in enumerate(st):
            if x is None:
                continue
            desc[s] = (1, x, 0)
            nz[s] = nutz(x, z[0], rng)
            z[0] += 1
            ul |= 1 << s
        tr = dict(commit=bool(desc), ul=ul, uc=0, crc=1, desc=desc, nutz=nz, ulctrl=None, ton_art=tuple(art))
        if reg is not None:
            tr["ton_reg"] = reg
        sz["teil"][k] = tr

    def qok(sz, k, slot, pos=None, sf_=None):
        """crc_ok von D_slot aus DL k (Vorgabe: rx DL k/(Ende + 2)); pos = Sendeposition, sf_ = gemeldeter Unterrahmen"""
        if pos is None:
            pos = rf._pos(k, DL_ENDE[slot] + 2 - 34) + vorlauf(sz)
        sz["ton_qok"].append((pos, slot, (k if sf_ is None else sf_) % 8))

    # (a) Art E (einzeln, T2), Vorlauf 17 + 6
    sz = basis(vorlauf=(17, 6))
    E = lambda **kw: ue_ton_wert(qart="E", **kw)                                 # noqa: E731
    teil(sz, 6)
    teil(sz, 7, art=(1, 1, 1, 1), reg=E(sr=1, srton=22), st=(None, None, 4, None))
    qok(sz, 7, 0), qok(sz, 7, 2), qok(sz, 7, 3)                  # D1 falsch: T2 Töne 0, 4 + SR 22 (n = 3)
    teil(sz, 8, art=(1, 0, 0, 0), st=(None, 12, None, None))
    qok(sz, 8, 0)                                                # D0 und D3 von DL 7: Töne 0, 6
    teil(sz, 9, art=(1, 2, 0, 0))
    qok(sz, 9, 0, pos=rf._pos(9, 29) + 1)                        # nach B von T2: zählt nicht -> PTT ohne Ton
    teil(sz, 10, art=(0, 1, 1, 0), reg=E(sr=1, srton=43))
    qok(sz, 10, 1, sf_=9), qok(sz, 10, 2)                        # D1 mit falschem Unterrahmen: Ton 4 + SR 43
    teil(sz, 11, reg=E(sr=1, sr_t1=1, srton=22), st=(3, 9, None, None))         # U0, T1 (SR 22), U1 lückenlos
    teil(sz, 12, art=(0, 0, 0, 2), reg=E(sr=1, sr_t1=1, srton=22), st=(None, None, 7, None))   # e23 sperrt T1
    teil(sz, 13, art=(1, 0, 0, 1))                               # sr steht noch: T2 Ton 0 + SR 22
    qok(sz, 13, 0), qok(sz, 13, 3)
    teil(sz, 14, art=(1, 1, 1, 1), reg=E(sr=1, srton=5), st=(14, None, 0, None))  # SR-Ton 5 < 8: kein SR
    for s_ in range(4):
        qok(sz, 14, s_)                                          # T2: Töne 0, 2, 4, 6 (n = 4, D3 von DL 13)
    teil(sz, 15, art=(1, 1, 1, 0), reg=E(sr=1, srton=22))
    for s_ in range(3):
        qok(sz, 15, s_)                                          # T2: Töne 0, 2, 4, 6 + SR 22 (n = 5)
    teil(sz, 16, reg=E(srton=22))
    teil(sz, 17, art=(1, 1, 0, 0))
    qok(sz, 17, 0, pos=rf._pos(17, 29) - 1), qok(sz, 17, 1, pos=rf._pos(17, 29) + 1)   # knapp vor / nach B
    teil(sz, 18)
    ton_e = dict(name="ton_e", sz=sz, kend=19, mode=0, k_von=6)
    L.append(ton_e)
    # (b) Art B (gebündelt, T2) und "aus", ohne Vorlauf
    sz = basis()
    B_ = lambda **kw: ue_ton_wert(qart="B", **kw)                                # noqa: E731
    teil(sz, 6)
    teil(sz, 7, art=(1, 1, 1, 0), reg=B_(sr=1, srton=25), st=(None, None, 9, None))
    for s_ in range(3):
        qok(sz, 7, s_)                                           # alle richtig, SR: Ton 1 (q* = 0)
    teil(sz, 8, art=(0, 1, 1, 0), reg=B_(srton=25))
    qok(sz, 8, 1), qok(sz, 8, 2)                                 # q* = 1: Ton 2
    teil(sz, 9, art=(1, 1, 1, 0), reg=B_(sr=1, srton=25), st=(5, None, 12, None))
    qok(sz, 9, 0), qok(sz, 9, 2)                                 # D1 falsch: nur SR-Ton 25
    teil(sz, 10, art=(1, 1, 0, 0), reg=B_(srton=25))
    qok(sz, 10, 0)                                               # D1 falsch, ohne SR: PTT ohne Ton
    teil(sz, 11, art=(0, 0, 0, 1))
    qok(sz, 11, 3)                                               # D3 -> Bericht in T2 von UL 12
    teil(sz, 12, reg=B_(sr=1, srton=25))                         # nur D3 (DL 11): q* = 3, mit SR Ton 7
    teil(sz, 13, reg=B_(sr=1, sr_t1=1, srton=9), st=(None, 2, None, None))      # T1: SR-Ton 9
    teil(sz, 14, art=(0, 2, 1, 0), reg=B_(srton=25))
    qok(sz, 14, 2)                                               # q* = 2: Ton 4 (D1 Rundsendung zählt nicht)
    teil(sz, 15, art=(1, 0, 0, 0))
    qok(sz, 15, 0, sf_=14)                                       # falscher Unterrahmen: PTT ohne Ton
    teil(sz, 16, art=(1, 1, 1, 1), reg=ue_ton_wert(qart="aus", sr=1, sr_t1=1, srton=35), st=(None, None, 3, None))
    for s_ in range(4):
        qok(sz, 16, s_)                                          # aus: keine Quittung; e23 sperrt T1
    teil(sz, 17)                                                 # aus: T1 SR-Ton 35
    teil(sz, 18)
    ton_b = dict(name="ton_b", sz=sz, kend=19, mode=0, k_von=6)
    L.append(ton_b)
    # (c) Art F (früh, T1), Vorlauf 17 + 6; derselbe Plan im Raster 390/391
    sz = basis(vorlauf=(17, 6))
    F_ = lambda **kw: ue_ton_wert(qart="F", **kw)                                # noqa: E731
    teil(sz, 6)
    teil(sz, 7, art=(1, 1, 0, 0), reg=F_(srton=26), st=(None, None, 6, None))
    qok(sz, 7, 0), qok(sz, 7, 1)                                 # T1: Ton 0
    teil(sz, 8, art=(0, 1, 0, 0), reg=F_(sr=1, srton=26))
    qok(sz, 8, 1)                                                # T1: Ton 3 (q* = 1 mit SR)
    teil(sz, 9, art=(0, 1, 0, 0), reg=F_(srton=26), st=(8, 1, None, None))
    qok(sz, 9, 1)                                                # T1: Ton 2 zwischen U0 und U1
    teil(sz, 10, art=(1, 1, 1, 0))
    for s_ in range(3):
        qok(sz, 10, s_)                                          # D2 zugeteilt: e23 sperrt T1
    teil(sz, 11, art=(1, 1, 0, 0), reg=F_(sr=1, srton=26), st=(None, None, 13, None))
    qok(sz, 11, 0), qok(sz, 11, 1, pos=rf._pos(11, 13) + 1)     # D1 nach B von T1: nur SR-Ton 26
    teil(sz, 12, reg=F_(srton=26))                               # nichts
    teil(sz, 13, reg=F_(sr=1, srton=26))                         # S leer, SR: Ton 26
    teil(sz, 14, art=(1, 0, 0, 2), reg=F_(srton=26))
    qok(sz, 14, 0)                                               # D3 Rundsendung: e23 sperrt T1
    teil(sz, 15, art=(1, 1, 0, 0))
    qok(sz, 15, 0)                                               # D1 falsch, ohne SR: PTT ohne Ton
    teil(sz, 16)
    ton_f = dict(name="ton_f", sz=sz, kend=17, mode=0, k_von=6)
    L.append(ton_f)
    L.append(dict(ton_f, name="ton_390", sz=dict(ton_f["sz"], cps=390), mode=1))
    # C2.14: dieselben Pläne von ton_e (Art E, T2, ue_t2_akt, n = 1 … 5, Vorlauf 23) und ton_b (Art B, aus, Vorlauf 0)
    #        im Raster 390/391
    L.append(dict(ton_e, name="ton_e_390", sz=dict(ton_e["sz"], cps=390), mode=1))
    L.append(dict(ton_b, name="ton_b_390", sz=dict(ton_b["sz"], cps=390), mode=1))
    # (d) Gegenproben: ton_en = 0 (Tafel ng3 geladen) und sw_en = 0 mit ton_en = 1: Typ 13 ist LEER, Strom = Stand C1
    L.append(dict(ton_e, name="ton_aus0", sz=dict(ton_e["sz"], ton_cfg=0)))
    L.append(dict(ton_b, name="ton_ohne_sw", sz=dict(ton_b["sz"], sw_en=0, sw_cfg=0)))
    return L


# ---------------------------------------------------------------------------------------------------- C3: Helfer
def hexbytes(s):
    """C3: "a9 52 …" -> [0xa9, 0x52, …]"""
    return [int(x, 16) for x in s.split()]


def ra_reg_wert(ring_l, send=1):
    """C3: Register 0x084 (bis Stufe 3 UE_RACH) = {send [16], ring_l [6:0]} wie pl_write_ue_ra (c3_naht.md §2.3, §12)"""
    return ((send & 1) << 16) | (int(ring_l) & 0x7F)


def sb_nutz(rahmen, zelle, bs_tx, ra_ziel, b_kode, si_stand=0, sr_periode=0, ra_offen=1):
    """C3: 48 Nutzbit des Systemblocks (c3_naht.md §2.2)"""
    return (((rahmen & 0xFF) << 40) | ((zelle & 0xFF) << 32) | ((bs_tx & 63) << 26) | ((ra_ziel & 63) << 20) |
            ((b_kode & 3) << 18) | ((si_stand & 7) << 15) | ((sr_periode & 1) << 14) | ((ra_offen & 1) << 13))


def ra_nutz(kennung, anlass):
    """C3: 26 Nutzbit der Anfrage (c3_naht.md §2.3)"""
    return ((kennung & 0xFFFFFF) << 2) | (anlass & 3)


def t3_block_ring(n, art, kennung=None):
    """C3: Nutzbits n (Zahl, MSB zuerst gesendet) -> (block als Zahl, Ringbytes wie im TXMEM) mit tbv_fest (T3 umlaufend,
    Ratenanpassung rm_index, Ringbit j = Bit j mod 8 von Byte j div 8; c3_naht.md §1 Nr. 5)"""
    k = tv.NUTZ[art]
    nb = np.array([[(int(n) >> (k - 1 - t)) & 1 for t in range(k)]], dtype=np.int64)
    bits = tv.block_bits(nb, art, None if kennung is None else [int(kennung)])
    ring = tv.kodiere_ring(bits, art)
    return tv.zahl(bits[0]), [int(b) for b in tv.ring_bytes(ring)[0]]


def sw_t3(kand, n, kennung):
    """C3: Eintrag teil[K]["sw"] mit dem T3-Ring eines Steuerworts (14 Byte + 2 Nullbytes)"""
    _, rb = t3_block_ring(n, "SW", kennung)
    return dict(kand=kand, ring=rb + [0] * (16 - len(rb)))


def blk_bits(ring, L, E):
    """C3: Sendebits e_j = Ring[j mod L], j < E (Ringbit i = Bit i mod 8 von Byte i div 8)"""
    rb = np.array([(int(ring[i // 8]) >> (i % 8)) & 1 for i in range(L)], dtype=np.int64)
    return rb[np.arange(E) % L]


def blk_takte(L, E):
    """C3: Takte des Coder-Auftrags kind 7 von der Annahme bis done (Kopf ng_tx_coder.v): 1 + E + R, R = Zahl der j < E
    mit (j mod L) mod 8 = 0; L = 0: 1"""
    if L == 0:
        return 1
    return 1 + E + sum(1 for j in range(E) if (j % L) % 8 == 0)


# ---------------------------------------------------------------------------------------------------- C3: Szenarien
def szenarien_c3():
    """C3: Systemblock (BS) und Anfrage (UE) mit Tafel symtab_ng4, sw_en = 1 (Sollwerte modell_c3); Gegenproben mit
    sw_en = 0 bzw. Tafel symtab_ng3 (Art 2/3 nicht da: Strom wie Stand C2)"""
    rng = np.random.default_rng(20261130)
    z = [0x5000]
    L = []
    sb_v = [dict(valid=1, l=192, ring=hexbytes(v["ring"])) for v in VEK_SB]
    ra_v = [dict(l=102, ring=hexbytes(v["ring"])) for v in VEK_RA]
    sw_v = [hexbytes(v["ring"]) + [0, 0] for v in VEK_SW]

    def roh(nbytes):
        return [int(v) for v in rng.integers(0, 256, nbytes)]

    def wort(kand):
        return sw_t3(kand, int(rng.integers(0, 1 << 20)), int(rng.choice([0x2A5C, 0xFFFE, 0x0001, 0x713E])))

    def bs_c3(**kw):
        sz = bs_basis(sw_en=1, tafel="ng4", sw_ops=1, c3=1)
        sz.update(kw)
        return sz

    def bteil(sz, k, sb=None, sw=(), daten=(None, None, None, None), commit=True):
        tr = bs_teil(k, list(daten), rng, z, commit=commit)
        tr["sw"] = list(sw)
        tr["ring_l"] = SW_RING_T3
        if sb is not None:
            tr["sb"] = sb
        sz["teil"][k] = tr

    # (a) BS, Raster 128, vier Rahmen: Systemblock-Vektoren 1 und 2 (Naht §15 Nr. 2) mit Steuerworten T3 (§15 Nr. 1) und
    #     Datenschlitzen D0–D2 (D2 teilt sich TXMEM Schlitz 2 mit dem Ring), sb_l = 0 (Referenz und Piloten, kein
    #     Auftrag), sb_valid = 0 (nichts gesendet), sb_valid in SF1/SF2 (wirkungslos)
    sz = bs_c3()
    bteil(sz, 8, sb=sb_v[0], sw=[dict(kand=0, ring=sw_v[0]), dict(kand=4, ring=sw_v[1])], daten=(14, 0, 14, None))
    bteil(sz, 9, sb=dict(valid=1, l=192, ring=roh(24)), sw=[dict(kand=3, ring=sw_v[2])], daten=(5, None, 9, 12))
    bteil(sz, 10, sb=dict(valid=1, l=192, ring=roh(24)), daten=(None, 7, 14, 2))
    bteil(sz, 12, sw=[wort(2)], daten=(0, None, None, 14))
    bteil(sz, 16, sb=sb_v[1], sw=[wort(1)], daten=(None, None, 14, None))
    bteil(sz, 17, sw=[wort(4)], daten=(3, None, None, None))
    bteil(sz, 24, sb=dict(valid=1, l=0, ring=roh(24)), sw=[wort(0)], daten=(0, 11, None, None))
    bteil(sz, 32, sb=dict(valid=0, l=192, ring=roh(24)), daten=(None, 14, None, None))
    L.append(dict(name="sb_a", sz=sz, kend=33, mode=0, k_von=0))
    # (b) BS, Randlängen L = 255, 1, 8 (Zufallsringe; L = 1: alle Zellen gleich) und Systemblock ohne COMMIT
    sz = bs_c3()
    bteil(sz, 8, sb=dict(valid=1, l=255, ring=roh(32)), daten=(0, None, None, None))
    bteil(sz, 16, sb=dict(valid=1, l=1, ring=roh(24)), sw=[wort(4)])
    bteil(sz, 24, sb=sb_v[0], daten=(14, None, None, None), commit=False)
    bteil(sz, 32, sb=dict(valid=1, l=8, ring=roh(24)), daten=(None, 14, None, None))
    L.append(dict(name="sb_rand", sz=sz, kend=33, mode=0, k_von=0))
    # (c) Raster 390/391 und derselbe Plan im Raster 128 (L = 191)
    sz = bs_c3(cps=390)
    bteil(sz, 8, sb=dict(valid=1, l=191, ring=roh(24)), sw=[dict(kand=0, ring=sw_v[0])], daten=(14, None, 0, None))
    L.append(dict(name="sb_390", sz=sz, kend=9, mode=1, k_von=0))
    L.append(dict(name="sb_390_128", sz=dict(sz, cps=128), kend=9, mode=0, k_von=0))
    # (d) Gegenproben: sw_en = 0 mit symtab_ng4 (Art 1–3 LEER) und symtab_ng3 mit gesetztem sb_valid (kein Art 2)
    sz = bs_c3(sw_en=0)
    bteil(sz, 8, sb=sb_v[0], sw=[dict(kand=4, ring=sw_v[1])], daten=(3, 14, 0, None))
    L.append(dict(name="sb_sw0", sz=sz, kend=9, mode=0, k_von=0))
    sz = bs_c3(tafel="ng3")
    bteil(sz, 8, sb=sb_v[1], sw=[dict(kand=4, ring=sw_v[0])], daten=(None, 14, 0, None))
    L.append(dict(name="sb_ng3", sz=sz, kend=9, mode=0, k_von=0))

    # UE: Plan mit U0 … U3 (U3 nur außerhalb von UL-SF0), U1 und U2 in mehreren Unterrahmen (ue_u1_akt, K11)
    def ue_c3(**kw):
        sz = dict(rolle="ue", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=6, ptt_lead=68, ptt_tail=34, teil={},
                  sw_en=1, tafel="ng4", c3=1, ra3={}, vorlauf=(17, 6))
        sz.update(kw)
        return sz

    def uteil(sz, k, st=(None, None, None, None)):
        desc, nz, ul = {}, {}, 0
        for s, x in enumerate(st):
            if x is None:
                continue
            assert not (k % 8 == 0 and s == 3), "UL-SF0 hat keinen Schlitz 3"
            desc[s] = (1, x, 0)
            nz[s] = nutz(x, z[0], rng)
            z[0] += 1
            ul |= 1 << s
        sz["teil"][k] = dict(commit=bool(desc), ul=ul, uc=0, crc=1, desc=desc, nutz=nz, ulctrl=None)

    # (e) UE, Raster 128, Vorlauf 17 + 6: Anfrage mit L = 0 (Referenz und Piloten), dann die Vektoren 1 und 2 (§15 Nr. 3)
    sz = ue_c3()
    uteil(sz, 6, st=(0, None, None, None))
    uteil(sz, 7, st=(None, 5, 9, None))
    sz["ra3"][8] = dict(l=0, ring=roh(13))
    uteil(sz, 8, st=(3, 12, 0, None))
    uteil(sz, 9, st=(None, 14, None, None))
    uteil(sz, 10, st=(None, None, 6, 11))
    uteil(sz, 12, st=(7, 1, None, None))
    sz["ra3"][16] = ra_v[0]
    uteil(sz, 16, st=(None, 9, None, None))
    uteil(sz, 17, st=(None, None, 14, None))
    sz["ra3"][24] = ra_v[1]
    uteil(sz, 24, st=(14, 0, None, None))
    L.append(dict(name="ra_a", sz=sz, kend=25, mode=0, k_von=6))
    # (f) UE, Randlängen L = 127, 1, 8 (Zufallsringe), ohne Vorlauf
    sz = ue_c3(vorlauf=(0, 0))
    sz["ra3"][8] = dict(l=127, ring=roh(16))
    uteil(sz, 8, st=(None, 4, 13, None))
    sz["ra3"][16] = dict(l=1, ring=roh(13))
    uteil(sz, 16, st=(2, None, None, None))
    sz["ra3"][24] = dict(l=8, ring=roh(13))
    uteil(sz, 24, st=(None, 3, 8, None))
    L.append(dict(name="ra_rand", sz=sz, kend=25, mode=0, k_von=6))
    # (g) Raster 390/391 und derselbe Plan im Raster 128
    sz = ue_c3(cps=390)
    sz["ra3"][8] = ra_v[0]
    uteil(sz, 7, st=(None, 6, None, None))
    uteil(sz, 8, st=(None, 4, 8, None))
    L.append(dict(name="ra_390", sz=sz, kend=9, mode=1, k_von=6))
    L.append(dict(name="ra_390_128", sz=dict(sz, cps=128), kend=9, mode=0, k_von=6))
    return L


def modell_sz(sz):
    """C1: Szenario für rahmen_fest: ring_l als Wert des 7-bit-Feldes SW_TAB[22:16] (L mod 128, Kopf: Entscheidung C1.9)"""
    if not any("ring_l" in (tr or {}) for tr in sz.get("teil", {}).values()):
        return sz
    teil = {}
    for k, tr in sz["teil"].items():
        if tr is not None and "ring_l" in tr:
            tr = dict(tr, ring_l=int(tr["ring_l"]) & 0x7F)
        teil[k] = tr
    return dict(sz, teil=teil)


# ---------------------------------------------------------------------------------------------------- Bau und Lauf
def bau(mdir, log, ersatz=None):
    """Verilator-Bau; Module über -y (ng/rtl vor fpga_ng/rtl), ersatz {modul: datei} ersetzt ein ng-Modul (Mutanten)"""
    shutil.rmtree(mdir, ignore_errors=True)
    rc, aus, sek = lauf(["verilator", "--binary", "--timing", "-O2", "-Wno-fatal", "-j", str(JOBS), "--Mdir", mdir,
                         "--top-module", "tb_tx_top", "-o", "tb", "-y", RTL, "-y", FRTL, "-y", COMMON,
                         '-GROM_DIR="%s/"' % os.path.join(FRTL, "rom"), '-GNROM_DIR="%s/"' % os.path.join(RTL, "rom"),
                         TB] + sorted((ersatz or {}).values()), log, timeout=1800)
    exe = os.path.join(mdir, "tb")
    return (exe if rc == 0 and os.path.isfile(exe) else None), rc, sek


def vorbereiten(run):
    d = os.path.join(LAUF, run["name"])
    os.makedirs(d, exist_ok=True)
    sz, kend = run["sz"], run["kend"]
    args = []
    if sz["rolle"] == "bs":
        ops_bs(sz, kend).schreibe(os.path.join(d, "ops.hex"))
    else:
        ops, dl = ops_ue(sz, kend)
        ops.schreibe(os.path.join(d, "ops.hex"))
        with open(os.path.join(d, "dl.hex"), "w") as f:
            for k, v in dl:
                f.write("%08x\n%08x\n" % (k, v))
            f.write("ffffffff\n00000000\n")
        args.append("+dl=" + os.path.join(d, "dl.hex"))
        if sz.get("ton_qok"):                          # C2: q_ok-Liste (Sendeposition, {sf, Schlitz})
            with open(os.path.join(d, "qok.hex"), "w") as f:
                for pos, slot, sf_ in sorted(sz["ton_qok"]):
                    f.write("%08x\n%08x\n" % (pos & 0xFFFFFFFF, ((sf_ & 7) << 2) | (slot & 3)))
                f.write("ffffffff\n00000000\n")
            args.append("+qok=" + os.path.join(d, "qok.hex"))
    ev = sorted([(rf._pos(k, f, 34), 1) for k, f in sz.get("flush", [])] +
                [(rf._pos(k, q), 2) for k, q in sz.get("rueckzug", [])])
    if ev:
        with open(os.path.join(d, "ev.hex"), "w") as f:
            for p, t in ev:
                f.write("%08x\n%08x\n" % (t, p & 0xFFFFFFFF))
            f.write("ffffffff\n00000000\n")
        args.append("+ev=" + os.path.join(d, "ev.hex"))
    args += ["+ops=" + os.path.join(d, "ops.hex"), "+out=" + os.path.join(d, "o"), "+kend=%d" % kend,
             "+hnap_strobe_mode=%d" % run["mode"], "+pace=%d" % run.get("pace", 0), "+seed=%d" % run.get("seed", 1)]
    return d, args


def simuliere(exe, run, timeout=1800):
    d, args = vorbereiten(run)
    for n in ("o.smp", "o.log", "o.sum"):
        try:
            os.remove(os.path.join(d, n))
        except OSError:
            pass
    rc, aus, sek = lauf([exe] + args, os.path.join(d, "sim.log"), timeout=timeout)
    return d, rc, sek


def lies_sum(d):
    s = {}
    try:
        for z in open(os.path.join(d, "o.sum")):
            if "=" in z:
                a, b = z.strip().split("=", 1)
                s[a] = int(b)
    except OSError:
        pass
    return s


def lies_smp(d):
    try:
        a = np.loadtxt(os.path.join(d, "o.smp"), dtype=np.int64, ndmin=2)
    except (OSError, ValueError):
        a = np.zeros((0, 6), dtype=np.int64)
    return a


def lies_log(d):
    jobs, done, starts, ev, logs, mapper = [], [], {}, [], {}, []
    wr, u2, orders, latch = [], [], {}, []           # C1: W, U, O, L
    tp, to, sd, ts, t2, tc, qk = [], [], [], [], [], [], []      # C2: TP, TO, SD, TS, T2, TC, QK
    wb, u1, sbz = [], [], []                                       # C3: WB, U1, SB
    sp, sn, sa, ss = [], [], [], []                                # C4.9: SP, SN, SA, SS
    try:
        for z in open(os.path.join(d, "o.log")):
            t = z.split()
            if not t:
                continue
            if t[0] in ("SP", "SN", "SA", "SS"):                      # C4.9
                {"SP": sp, "SN": sn, "SA": sa, "SS": ss}[t[0]].append(tuple(int(x) for x in t[1:]))
            elif t[0] == "WB":
                wb.append((int(t[1]), int(t[2]), int(t[3])))
            elif t[0] == "U1":
                u1.append(tuple(int(x) for x in t[1:5]))
            elif t[0] == "SB":
                sbz.append((int(t[1]), int(t[2])))
            elif t[0] == "TP":
                tp.append((int(t[1]), int(t[2]), int(t[3]), int(t[4])))
            elif t[0] == "TO":
                to.append((int(t[1]), int(t[2]), int(t[3], 16), int(t[4]), int(t[5]), int(t[6])))
            elif t[0] == "SD":
                sd.append((int(t[1]), int(t[2])))
            elif t[0] == "TS":
                ts.append((int(t[1], 16), int(t[2]), int(t[3])))
            elif t[0] == "T2":
                t2.append(tuple(int(x) for x in t[1:5]))
            elif t[0] == "TC":
                tc.append((int(t[1]), int(t[2])))
            elif t[0] == "QK":
                qk.append((int(t[1]), int(t[2]), int(t[3])))
            elif t[0] == "W":
                wr.append((int(t[1]), int(t[2]), int(t[3])))
            elif t[0] == "LT":
                latch.append((int(t[1]), -1, -1, int(t[2])))
            elif t[0] == "U":
                u2.append(tuple(int(x) for x in t[1:5]))
            elif t[0] == "O":
                orders[int(t[1])] = (int(t[2]), int(t[3]), int(t[4], 16))
            elif t[0] == "L":
                latch.append((int(t[1]), int(t[2]), int(t[3], 16), int(t[-1])))
            elif t[0] == "C":
                jobs.append(tuple(int(x) for x in t[1:7]))
            elif t[0] == "D":
                done.append(tuple(int(x) for x in t[1:9]))
            elif t[0] == "M":
                mapper.append(tuple(int(x) for x in t[1:4]))
            elif t[0] == "S":
                starts[int(t[1])] = int(t[2])
            elif t[0] == "E":
                ev.append((int(t[1]), int(t[2]), int(t[3])))
            elif t[0] == "LOG":
                logs[int(t[1])] = int(t[3], 16)
    except OSError:
        pass
    return dict(jobs=jobs, done=done, starts=starts, ev=ev, logs=logs, mapper=mapper, wr=wr, u2=u2, orders=orders,
                latch=latch, tp=tp, to=to, sd=sd, ts=ts, t2=t2, tc=tc, qk=qk, wb=wb, u1=u1, sb=sbz,
                sp=sp, sn=sn, sa=sa, ss=ss)


_MODELL = {}


def modell(run):
    """rahmen_fest je Lauf (C1: einmal gerechnet, auch für die Mutanten; hängt nicht vom RTL ab); C2: Läufe mit Tönen
    über modell_ton"""
    if run["name"] not in _MODELL:
        if run["sz"].get("c3"):                                     # C3: Systemblock, Anfrage (modell_c3)
            _MODELL[run["name"]] = modell_c3(run)
        elif run["sz"].get("ton_pruef"):
            _MODELL[run["name"]] = modell_ton(run)
        else:
            _MODELL[run["name"]] = rf.rahmen(modell_sz(run["sz"]), run["k_von"], run["kend"])
    return _MODELL[run["name"]]


# ---------------------------------------------------------------------------------------------------- C2: Töne, Sollwerte
def ue_ton_wert(sr=0, sr_t1=0, qart="E", srton=0, sond=0):
    """C2: UE_TON wie pl_ue_ton_wert (c2_naht.md §6): [0] sr, [1] sr_t1, [5:4] qart, [13:8] srton; C4.9: [2] sond"""
    return ((sr & 1) | ((sr_t1 & 1) << 1) | ((sond & 1) << 2) | (QART_NAME.index(qart) << 4) |
            ((srton & 0x3F) << 8))


def vorlauf(sz):
    """C2: Vorlauf des UE-Senders in Abtastwerten (UL_OFFSET_SMP + TIMING_ADVANCE)"""
    return sum(sz.get("vorlauf", (0, 0)))


def ton_aktiv(sz):
    """C2: Typ 13 ist ein Tonsymbol: UE, NG_CFG[6] und NG_CFG[4], Tafel symtab_ng3 geladen (sonst LEER)"""
    return (sz["rolle"] == "ue" and bool(sz.get("ton_cfg")) and bool(sz.get("sw_cfg", sz.get("sw_en", 0))) and
            sz.get("tafel") == "ng3")


def c1_szenario(sz):
    """C2: Szenario für rahmen_fest ohne die Schlüssel dieses Prüfstands (ton_*, tafel): rahmen_fest rechnet den Stand
    C1 (UL-Tafel von symtab_ng2 = symtab_ng1; UL 14 LEER, UL 30 ULCTRL ohne Zuteilung = nicht gesendet)"""
    rsz = {a: b for a, b in sz.items() if not a.startswith("ton_") and a != "tafel"}
    rsz["teil"] = {k: (None if tr is None else {a: b for a, b in tr.items() if not a.startswith("ton_")})
                   for k, tr in sz.get("teil", {}).items()}
    return rsz


def ton_ablauf(sz, k_von, kend):
    """C2: Regel c2_naht.md §2.3/§3.2 unabhängig vom RTL, Ereignis für Ereignis in Sendepositionen des UE (tx):
      A(K)  ue_dlctrl_stb des Prüfstands bei rx DL K/2 = tx _pos(K − 1, 32) + Vorlauf (rx = tx + 2312 − Vorlauf),
            danach im Block K: R(K) UE_TON lesen, W(K) UE_TON schreiben
      Q     q_ok_stb aus sz["ton_qok"]
      P     pt-Ereignis des Tonsymbols: _pos(K, 14 bzw. 30) − 68 − V (V = PTT.lead + 1)
      B     tx_sym_start des Symbols davor: _pos(K, 13 bzw. 29)
      L     Latch-Punkt lt 63: _pos(K, 63) − LATCH_LEAD·68 − V (löscht ue_t2_akt)
    Maske mit ton_fest.quittungsmaske; Rückgabe dict(p, b, sd, ts, tc, t2, r, label, q_label)"""
    V = sz.get("ptt_lead", 68) + 1
    ll = sz.get("latch_lead", 2)
    vl = vorlauf(sz)
    akt = ton_aktiv(sz)
    T = sz.get("teil", {})
    ev = []
    for k in range(1, kend + 1):
        a = rf._pos(k - 1, 32) + vl
        ev.append((a, 0, "A", k))
        if T.get(k) is not None and k != 4:          # Block K (ops_ue; Block 4 setzt nur die Epoche)
            ev.append((a, 1, "R", k))
            ev.append((a, 2, "W", k))
    for k in range(max(1, k_von - 1), kend):
        for t, q in enumerate(TON_SYM):
            ev.append((rf._pos(k, q) - rf.SYM - V, 4, "P", (k, t)))
            ev.append((rf._pos(k, q - 1), 5, "B", (k, t)))
        ev.append((rf._pos(k, 63) - ll * rf.SYM - V, 6, "L", k))
    for pos, slot, sf_ in sz.get("ton_qok", []):
        ev.append((pos, 3, "Q", (slot, sf_)))
    ev.sort(key=lambda e: (e[0], e[1]))
    gleich = [e for e in ev if e[2] == "Q" and any(x[0] == e[0] and x[2] in ("A", "B") for x in ev)]
    assert not gleich, "q_ok fällt auf die Position eines Ereignisses A oder B: %s" % (gleich[:1],)
    z, ok = [False] * 3, [False] * 3
    z3n = z3 = ok3 = e23 = False
    sfm = sf3 = 0
    reg = 0                                          # UE_TON im Registerblock
    ut = (0, 0)                                      # bei P gelatcht: (srton, qart)
    tp = tsp = t2 = False
    st = 0                                           # ue_ton_st
    lp = None                                        # letztes P (für die Abdeckung)
    aus = dict(p=[], b=[], sd=[], ts=[], tc={}, t2=[], r=[], label=[], q_label=[])
    for pos, _, art, d in ev:
        if art == "A":
            if akt:
                a_ = tuple((T.get(d) or {}).get("ton_art", (0, 0, 0, 0)))
                z = [a_[q] == 1 for q in range(3)]
                ok = [False] * 3
                z3n = a_[3] == 1
                sfm = d % 8
                e23 = a_[2] != 0 or a_[3] != 0
        elif art == "R":
            if sz.get("ton_log"):
                aus["r"].append((d, (reg & M_UE_TON) | (st << 16)))
        elif art == "W":
            v = T[d].get("ton_reg")
            if v is not None:
                reg = v & M_UE_TON
        elif art == "Q":
            if akt:
                slot, sf_ = d
                if slot <= 2:
                    if z[slot] and sf_ == sfm:
                        ok[slot] = True
                    aus["q_label"].append("q_ok ohne Merker" if not z[slot] else
                                          ("q_ok falscher Unterrahmen" if sf_ != sfm else "q_ok gezählt"))
                else:
                    if z3 and sf_ == sf3:
                        ok3 = True
                    aus["q_label"].append("q_ok D3 ohne Merker" if not z3 else
                                          ("q_ok D3 falscher Unterrahmen" if sf_ != sf3 else "q_ok D3 gezählt"))
        elif art == "P":
            if not akt:
                continue
            k, t = d
            go = k >= sz["k_start"]
            sr, sr_t1, qart, srton = reg & 1, (reg >> 1) & 1, (reg >> 4) & 3, (reg >> 8) & 63
            srg = 8 <= srton <= 43
            s1 = z[0] or z[1]
            s2 = any(z) or z3
            if t == 1:
                sp = bool(sr and srg and qart in (0, 1) and s2)
                on = bool(go and qart in (0, 1) and s2)
                gesperrt = False
            else:
                sp = bool(sr and srg and (qart == 2 or sr_t1))
                on = bool(go and not e23 and ((qart == 2 and s1) or sp))
                gesperrt = bool(go and e23 and ((qart == 2 and s1) or sp))
            ut = (srton, qart)
            tp, tsp = on, on and sp
            lp = dict(k=k, t=t, pos=pos, on=on, sp=sp, gesperrt=gesperrt, s=(s1 if t == 0 else s2))
            aus["p"].append(lp)
            if on and t == 1:
                t2 = True
                aus["t2"].append((1, pos))
        elif art == "B":
            if not akt:
                continue
            k, t = d
            srton, qart = ut
            if not tp:
                m_ = np.zeros(tf.NT, dtype=bool)
            elif t == 0:
                if qart == 2:
                    m_ = tf.quittungsmaske("F", z[:2], ok[:2], sr=tsp, sr_ton=srton, t1=True)
                else:
                    m_ = tf.quittungsmaske("E", [], [], sr=tsp, sr_ton=srton, t1=True)
            elif qart in (0, 1):
                m_ = tf.quittungsmaske("EB"[qart], z + [z3], ok + [ok3], sr=tsp, sr_ton=srton)
            else:
                m_ = np.zeros(tf.NT, dtype=bool)
            ton8 = sum(1 << i for i in range(8) if m_[i])
            srs = bool(tsp and srton < tf.NT and m_[srton])
            n = int(m_.sum())
            assert n == bin(ton8).count("1") + int(srs), (k, t, np.nonzero(m_)[0])
            assert not tsp or srs or (ton8 & 0xAA), (k, t)          # SR steckt im Symbol (Ton srton oder 2q* + 1)
            sd = bool(tp and tsp)
            # Zeile der Regel (Abdeckung)
            qa = QART_NAME[qart]
            if t == 0:
                if not tp:
                    lab = ("T1 durch e23 gesperrt (%s)" % ("F" if qart == 2 else "E/B/aus")) if lp["gesperrt"] else \
                        "T1 ohne PTT"
                elif qart == 2:
                    lab = ("T1 F 2q*+1" if ton8 & 0xA else "T1 F 2q*") if ton8 else (
                        "T1 F nur SR" if srs else "T1 F PTT ohne Ton")
                else:
                    lab = "T1 %s SR" % qa
            else:
                if qart in (2, 3):
                    lab = "T2 F/aus nie"
                elif not tp:
                    lab = "T2 %s ohne Zuteilung" % qa
                elif qart == 0:
                    lab = ("T2 E Quittungen+SR" if srs else "T2 E Quittungen") if ton8 else (
                        "T2 E nur SR" if srs else "T2 E PTT ohne Ton")
                else:
                    lab = ("T2 B 2q*+1" if ton8 & 0xAA else "T2 B 2q*") if ton8 else (
                        "T2 B nur SR" if srs else "T2 B PTT ohne Ton")
            qs = None
            if ton8 and (qart == 1 or (qart == 2 and t == 0)):
                qs = ((ton8 & -ton8).bit_length() - 1) // 2            # q* aus dem einen Ton 2q* (+1)
            mit_d3 = bool(t == 1 and z3 and tp)
            b = dict(k=k, t=t, q=TON_SYM[t], pos=rf._pos(k, TON_SYM[t]), pos_b=pos, maske=m_, ton8=ton8, sr=srs,
                     srton=srton, n=n, send=n > 0, sd=sd, label=lab, qs=qs, mit_d3=mit_d3)
            aus["b"].append(b)
            aus["label"].append(lab)
            if sd:
                aus["sd"].append(pos)
                reg &= ~1                                               # ue_sr_done löscht UE_TON.sr
            if n:
                aus["tc"][pos] = n
            neu = ((st & 0x01FF) | (int(srs) << 13) | ((ton8 & 0xF) << 9)) if t == 0 else \
                ((st & 0x3E00) | (int(srs) << 8) | ton8)
            if neu != st:
                aus["ts"].append((neu, pos))
            st = neu
            if t == 0 and qart == 2:                                    # nach T1 bei Art F
                z[0] = z[1] = False
            if t == 1:                                                  # nach T2
                z, ok = [False] * 3, [False] * 3
                e23 = False
                z3, sf3, ok3, z3n = z3n, sfm, False, False
            tp = tsp = False
        elif art == "L":
            if akt and t2:
                t2 = False
                aus["t2"].append((0, pos))
    return aus


def ng_x(m, sz, pp):
    """C2: IFFT-Ausgang x[0 … 63] (s27.8) der NG-Spur in Periode pp, wie rahmen_fest ihn spielt (Nachbarn eines
    Tonsymbols: NG_REF, letztes Datensymbol eines Schlitzes oder nichts)"""
    per = m["perioden"]
    null = (np.zeros(64, dtype=np.int64), np.zeros(64, dtype=np.int64))
    if pp < 0 or pp >= len(per):
        return null
    e = per[pp]
    if not e["send"] or e["typ"] not in (rf.T_NG_REF, rf.T_NG_DATA) or e["rueck"]:
        return null
    if e["typ"] == rf.T_NG_REF:
        return rf.ng_symbol(True)
    if not e["zellen"]:
        return rf.ng_symbol(False, e["zeile"])
    tab = rf.tafel(sz["rolle"], e["k"], sz.get("sw_en", 0))
    slot = tab[e["q"]]["slot"]
    q_ref = max(q for q in range(e["q"]) if tab[q]["typ"] == rf.T_NG_REF and tab[q]["slot"] == slot)
    n = e["q"] - q_ref - 1
    assert 0 <= n < 13, (e["k"], e["q"], n)
    sl = [x for x in m["schlitze"] if x["k"] == e["k"] and x["slot"] == slot][0]
    zi, zq = rf.ng_zellen(sl["stufe"], sl["bits"])
    return rf.ng_symbol(False, e["zeile"], zi[40 * n: 40 * n + 40], zq[40 * n: 40 * n + 40])


def ton_strom(m, sz, k_von, ta):
    """C2: Sollstrom mit Tonsymbolen. m = rahmen_fest (Stand C1) desselben Plans; jedes gesendete Tonsymbol (ta["b"])
    nach ton_fest S-T1 … S-T3: Raster ton_zellen, IFFT (schlitz_fest S3), Fenster W1 mit dem Auslauf der Vorperiode und
    in die Folgeperiode (S4), Summe mit der alten Spur (dort 0) und G33 wie rahmen_fest (S5); PTT des Tonsymbols = la_on
    am Punkt P. Rückgabe wie rahmen_fest.rahmen."""
    per = m["perioden"]
    P = len(per)
    SYM = rf.SYM
    sende = [b for b in ta["b"] if b["send"]]
    an_p = [pe for pe in ta["p"] if pe["on"]]
    if not sende and not an_p:
        return m
    win = int(sz.get("win_en", 1))
    lp = int(sz.get("lp_en", 1))
    gi = m["ng_i"].reshape(P, SYM).copy()
    gq = m["ng_q"].reshape(P, SYM).copy()
    ai = m["alt_i"].reshape(P, SYM)
    aq = m["alt_q"].reshape(P, SYM)
    gs = np.zeros((P, SYM), dtype=bool)
    chg = np.zeros((P, SYM), dtype=bool)
    idx = (np.arange(SYM) + 60) % 64
    for b in sende:
        p = (b["k"] - k_von) * 64 + b["q"]
        if not 0 <= p < P:
            continue
        assert not per[p]["send"] and per[p]["typ"] in (rf.T_LEER, rf.T_ULCTRL), (b["k"], b["q"], per[p])
        assert not ai[p].any() and not aq[p].any()
        Xr, Xi = tf.ton_zellen(b["maske"][None, :])
        xr, xi = sf.Sender.ifft(Xr, Xi)
        xv = ng_x(m, sz, p - 1)
        xn = ng_x(m, sz, p + 1)
        for g, x, v_, n_ in ((gi, xr[0], xv[0], xn[0]), (gq, xi[0], xv[1], xn[1])):
            roh = sf.fx_trunc0(x[idx], 8)
            if win:
                roh[0] = sf.fx_trunc0(x[60] + v_[0], 9)
            g[p] = sf.sat(roh, 16)
            gs[p] |= roh != sf.sat(roh, 16)
            chg[p] = True
            if win and p + 1 < P:
                assert ai[p + 1, 0] == 0 and aq[p + 1, 0] == 0
                r1 = sf.fx_trunc0(n_[60] + x[0], 9)
                g[p + 1, 0] = sf.sat(r1, 16)
                gs[p + 1, 0] |= bool(r1 != sf.sat(r1, 16))
                chg[p + 1, 0] = True
    si = ai + gi
    sq = aq + gq
    ov = (si != sf.sat(si, 16)) | (sq != sf.sat(sq, 16))
    vi = sf.sat(si, 16).reshape(-1)
    vq = sf.sat(sq, 16).reshape(-1)
    vs = m["vor_sat"].reshape(P, SYM).copy()
    vs[chg] = (gs | ov)[chg].astype(np.int64)
    vs = vs.reshape(-1)
    tag = m["tag"]
    # G33 wie rahmen_fest.rahmen
    if lp:
        h = sf.g33()
        N = len(vi)
        ys = []
        ysat = None
        for v in (vi, vq):
            acc = np.zeros(N, dtype=np.int64)
            for kk in range(sf.N_G33):
                acc[kk:] += h[kk] * v[:N - kk]
            y = sf.rshr(acc, sf.F_G33)
            s_ = (y != sf.sat(y, 16))
            ysat = s_ if ysat is None else (ysat | s_)
            ys.append(sf.sat(y, 16))
        oi = np.concatenate([[0], ys[0][:-1]])
        oq = np.concatenate([[0], ys[1][:-1]])
        osat = np.concatenate([[0], ysat[:-1].astype(np.int64)])
        ofirst = np.concatenate([[0], tag[:-1]])
    else:
        oi, oq, osat, ofirst = vi.copy(), vq.copy(), vs.copy(), tag.copy()
    # PTT wie rahmen_fest.rahmen, das Tonsymbol mit der Entscheidung am Punkt P
    an = np.array([1 if (p_["send"] and ((p_["typ"] != 0 and p_["typ"] <= 9) or p_["typ"] in (11, 12))) else 0
                   for p_ in per], dtype=np.int64)
    for pe in an_p:
        p = (pe["k"] - k_von) * 64 + TON_SYM[pe["t"]]
        if 0 <= p < P:
            an[p] = 1
    an_v = np.concatenate([[0], an[:-1]])
    an_n = np.concatenate([an[1:], [0]])
    S = an | (an_v & an_n)
    ptt = np.zeros(len(vi), dtype=np.int64)
    lead, tail = sz.get("ptt_lead", 68), sz.get("ptt_tail", 0)
    for p in np.nonzero(S)[0]:
        a = max(0, p * SYM - lead)
        e = min(len(ptt), p * SYM + SYM - 1 + tail + 1)
        ptt[a:e] = 1
    aus = dict(m)
    aus.update(vor_i=vi, vor_q=vq, vor_sat=vs, aus_i=oi, aus_q=oq, aus_sat=osat, aus_first=ofirst, ptt=ptt,
               ng_i=gi.reshape(-1), ng_q=gq.reshape(-1))
    return aus


def rf_ton_sz(sz, kend):
    """C2.14: Szenario dieses Prüfstands -> Schlüssel des Tonteils von rahmen_fest (c2_naht.md §13 Nr. 2; Kopf,
    Abgleich C2.14). Prüft, dass die abweichenden Lagen von Ereignis A und UE_TON-Schreibzugriff die Reihenfolge der
    Ereignisse nicht ändern."""
    rsz = c1_szenario(sz)
    rsz["sw_en"] = int(sz.get("sw_cfg", sz.get("sw_en", 0)))
    rsz["ton_en"] = 1 if sz.get("ton_cfg") else 0
    if sz.get("tafel") == "ng3":
        rsz["tafel"] = "ng3"
    rsz["ue_ton"] = 0                                         # Rücksetzwert von UE_TON (die Software schreibt im Block)
    V = sz.get("ptt_lead", 68) + 1
    vl = vorlauf(sz)
    teil = {}
    for k in range(1, kend + 1):
        tr = sz["teil"].get(k)
        e = dict(rsz["teil"][k]) if tr is not None else dict(commit=False)
        e["dl"] = [int(a) & 3 for a in (tr.get("ton_art", (0, 0, 0, 0)) if tr is not None else (0, 0, 0, 0))]
        if tr is not None and tr.get("ton_reg") is not None:
            assert k != 4, "Block 4 setzt nur die Epoche (ops_ue): kein UE_TON-Schreibzugriff möglich"
            e["ue_ton"] = int(tr["ton_reg"])
        teil[k] = e
    for pos, slot, sf_ in sz.get("ton_qok", []):
        kk = [K for K in range(pos // rf.SF_SMP - 6, pos // rf.SF_SMP + 2) if K % 8 == sf_ % 8]
        assert len(kk) == 1 and 1 <= kk[0] <= kend, (pos, slot, sf_, kk)
        qo = teil[kk[0]].setdefault("q_ok", {})
        assert slot not in qo, "zwei q_ok mit demselben Schlitz unter K = %d" % kk[0]
        qo[slot] = int(pos)
    rsz["teil"] = teil
    # Lagen: Ereignis A im Prüfstand _pos(K − 1, 32) + Vorlauf, im Modell _pos(K − 1, 36): dazwischen weder ein q_ok
    # noch ein Punkt P/B. UE_TON-Schreibzugriff (und -Lesen) im Prüfstand gleich nach A (Block K, Rand 20 Abtastwerte),
    # im Modell _pos(K, 0) − 68 − V − 2: dazwischen kein Punkt P/B (ein q_ok wirkt auf andere Merker als UE_TON).
    qp = [p for p, _, _ in sz.get("ton_qok", [])]
    for k in range(1, kend + 1):
        a_tb, a_rf = rf._pos(k - 1, 32) + vl, rf._pos(k - 1, 36)
        w_rf = rf._pos(k, 0) - rf.SYM - V - 2
        fa = (min(a_tb, a_rf) - 1, max(a_tb, a_rf) + 1)
        fw = (min(a_tb, w_rf) - 1, max(a_tb + 20, w_rf) + 1)
        assert not any(fa[0] <= p <= fa[1] for p in qp), "q_ok zwischen den Lagen von Ereignis A (K = %d)" % k
        for q in TON_SYM:
            for X in (rf._pos(k - 1, q) - rf.SYM - V, rf._pos(k - 1, q - 1), rf._pos(k, q) - rf.SYM - V, rf._pos(k, q - 1)):
                assert not (fa[0] <= X <= fa[1] or fw[0] <= X <= fw[1]), \
                    "Punkt P/B zwischen den Lagen von Ereignis A bzw. UE_TON-Schreiben (K = %d)" % k
    return rsz


def modell_ton(run):
    """C2: Sollwerte eines Laufs ton_*. C2.14: verbindlich ist rahmen_fest MIT Tonteil (rf_ton_sz); der Sollwertweg von
    C2.8 – rahmen_fest (Stand C1, ohne Töne) + ton_ablauf (Regel) + ton_strom (Töne) – bleibt als Gegenmodell (m["pb"]),
    ton_ablauf liefert weiter die Lesewerte von UE_TON am Blockanfang und die Abdeckung (m["ton"])."""
    sz = run["sz"]
    kv, kend = run["k_von"], run["kend"]
    ta = ton_ablauf(sz, kv, kend)
    m_pb = ton_strom(rf.rahmen(modell_sz(c1_szenario(sz)), kv, kend), sz, kv, ta)
    m = dict(rf.rahmen(rf_ton_sz(sz, kend), kv, kend))
    m["ton"] = ta
    m["pb"] = {x: m_pb[x] for x in ("vor_i", "vor_q", "vor_sat", "aus_i", "aus_q", "aus_sat", "aus_first", "ptt")}
    m["pb_auftraege"], m["pb_fehler"] = m_pb["auftraege"], m_pb["fehler"]
    return m


def rf_listen(m, kv, kend):
    """C2.14: Sollwerte der Tonsignale aus dem Tonteil von rahmen_fest (toene, t2_akt) in der Form der Logzeilen:
    to [(pos, send, job_ton, job_sr, job_srton)], tp {(K, q): la_on}, sd [Punkt B], tc {Punkt B: n}, ts [(ue_ton_st,
    Punkt B)] bei Wechsel, t2 [(Pegel, pos)], lesen {K: UE_TON am Anfang von Block K} (= nach Punkt B von T2 in UL K − 1)"""
    tl = [t for t in m.get("toene", []) if kv <= t["k"] < kend]
    to = [(rf._pos(t["k"], t["q"]), int(t["send"]), int(t["job_ton"]), int(t["job_sr"]), int(t["job_srton"]))
          for t in tl]
    tp = {(t["k"], t["q"]): int(t["la_on"]) for t in tl}
    sd = [t["b_pos"] for t in tl if t["sr_done"]]
    tc = {t["b_pos"]: t["n"] for t in tl if t["n"]}
    ts, alt = [], 0
    for t in tl:
        if t["ton_st"] != alt:
            ts.append((t["ton_st"], t["b_pos"]))
            alt = t["ton_st"]
    t2 = sorted([(1, a) for a, _ in m.get("t2_akt", [])] + [(0, b) for _, b in m.get("t2_akt", [])], key=lambda x: x[1])
    lesen = {t["k"] + 1: t["ue_ton_lesen"] for t in tl if t["q"] == TON_SYM[1]}
    return dict(to=to, tp=tp, sd=sd, tc=tc, ts=ts, t2=t2, lesen=lesen, n=sum(t["n"] for t in tl),
                unsicher=sum(1 for t in tl if t["unsicher"]))


def vergleiche(run, d, rc, sek, still=False, kenn="K4"):
    """Ein Lauf gegen das Modell. Rückgabe (ok, Zeile, Messwerte); merkt Prüfpunkte, außer still = True."""
    sz, kend, kv = run["sz"], run["kend"], run["k_von"]
    m = modell(dict(run, name=run.get("modell", run["name"])))
    s = lies_sum(d)
    a = lies_smp(d)
    lg = lies_log(d)
    erg = []                                   # (Name, ok, Wert)
    erg.append(("Lauf beendet", rc == 0 and s.get("FINISHED") == 1, "rc=%d, %.0f s, %d Takte" % (rc, sek, s.get("CYCLES", -1))))
    p0, p1 = kv * rf.SF_SMP, kend * rf.SF_SMP
    sel = (a[:, 0] >= p0) & (a[:, 0] < p1) if len(a) else np.zeros(0, dtype=bool)
    b = a[sel]
    luecke = len(b) != p1 - p0 or (len(b) and not np.array_equal(b[:, 0], np.arange(p0, p1)))
    # vor dem verglichenen Bereich (UE: vor der Epoche) muss der Strom 0 sein
    vor = a[(np.arange(len(a)) < np.argmax(sel)) if sel.any() else np.zeros(len(a), dtype=bool)]
    erg.append(("Sendepositionen lückenlos, davor nur Nullwerte", not luecke and (len(vor) == 0 or not vor[:, 1:3].any()),
                "%d Werte (%d..%d), davor %d" % (len(b), p0, p1 - 1, len(vor))))
    fehl = {}
    if not luecke:
        for name, spalte, soll in (("I", 1, m["aus_i"]), ("Q", 2, m["aus_q"]), ("sat", 3, m["aus_sat"]),
                                   ("first", 4, m["aus_first"]), ("ptt", 5, m["ptt"])):
            fehl[name] = np.nonzero(b[:, spalte] != soll)[0]
        n_io = len(np.union1d(fehl["I"], fehl["Q"]))
        erst = ""
        if n_io:
            i0 = int(np.union1d(fehl["I"], fehl["Q"])[0]) + p0
            k0, r0 = divmod(i0, rf.SF_SMP)
            erst = ", erste Abweichung K %d sym %d n %d: ist (%d, %d) soll (%d, %d)" % (
                k0, r0 // 68, r0 % 68, a[sel][i0 - p0, 1], a[sel][i0 - p0, 2], m["aus_i"][i0 - p0], m["aus_q"][i0 - p0])
        erg.append(("Abtaststrom I/Q = rahmen_fest", n_io == 0, "%d Werte, %d abweichend%s" % (len(b), n_io, erst)))
        erg.append(("Sättigungsmerker, tx_first, PTT = rahmen_fest",
                    len(fehl["sat"]) == 0 and len(fehl["first"]) == 0 and len(fehl["ptt"]) == 0,
                    "sat %d/%d, first %d/%d, ptt %d/%d abweichend" % (
                        len(fehl["sat"]), int(m["aus_sat"].sum()), len(fehl["first"]), int(m["aus_first"].sum()),
                        len(fehl["ptt"]), int(m["ptt"].sum()))))
    else:
        erg.append(("Abtaststrom I/Q = rahmen_fest", False, "nicht verglichen (Lücke)"))
        erg.append(("Sättigungsmerker, tx_first, PTT = rahmen_fest", False, "nicht verglichen (Lücke)"))
    erg.append(("tx_stb 4 Takte nach tb_stb, Software ohne Fehler", s.get("N_TXSTB_BAD", 1) == 0 and s.get("N_SW_ERR", 1) == 0
                and s.get("N_MISS_BLOCK", 1) == 0, "txstb_bad=%s sw_err=%s miss=%s" % (
                    s.get("N_TXSTB_BAD"), s.get("N_SW_ERR"), s.get("N_MISS_BLOCK"))))
    soll_jobs = [j for j in m["auftraege"]]
    ist_jobs = [j[:5] for j in lg["jobs"]]
    erg.append(("Coder-Aufträge (kind, Stufe, rv, Parität, Slot) = Modell", ist_jobs == [j[2] for j in soll_jobs],
                "%d ist, %d soll" % (len(ist_jobs), len(soll_jobs))))
    fsoll = m["fehler"]
    fist = {bit: s.get("N_ERRVEC%d" % bit, -1) for bit in range(10)}
    erg.append(("Fehlerpulse err_vec[9:0] = Modell", all(fist[bit] == fsoll[bit] for bit in range(10)),
                "ist %s soll %s" % ("".join("%d:%d " % (b_, fist[b_]) for b_ in range(10) if fist[b_]),
                                    "".join("%d:%d " % (b_, fsoll[b_]) for b_ in range(10) if fsoll[b_]))))
    # Coder: Bitspeicher-Schreibzugriffe je Auftrag (Datenschlitz: E Bits ab Bank·4160 lückenlos, letzter Zugriff im
    # Takt vor done; Steuerkanal: done_len Zugriffe) und ng_mapper je Datensymbol 40 Zellen in 5 + 40·(Qm + 2) Takten
    schl = []
    for (kind, st, rv_, par, slot, _), dn in zip(lg["jobs"], lg["done"]):
        cyc_d, err_, dlen, takte, nwr, erst, letzt, vor_ = dn
        if kind in (0, 3) and st > 14:
            ok_ = False                          # Stufe 15 darf den Coder nie erreichen (Deskriptor ungültig)
        elif kind in (0, 3):
            e_ = stufen.groessen(st)[2]
            ok_ = (err_ == 0 and dlen == e_ and nwr == e_ and erst == (slot & 1) * 4160 and letzt == erst + e_ - 1
                   and vor_ == 1 and takte == rf.kodier_takte(st))
        elif kind in (rf.K_STEUER, K_BLOCK) and dlen == 0:
            ok_ = err_ == 0 and nwr == 0 and takte == 1        # C1: kein auswertbarer Eintrag; C3: kind 7 mit L = 0
        else:
            ok_ = err_ == 0 and nwr == dlen and vor_ == 1
        if not ok_:
            schl.append((kind, st, slot, dn))
    erg.append(("Coder: Bitspeicher E Bits ab Bank·4160, done nach letztem Schreiben, Takte = Formel", not schl and
                len(lg["done"]) >= len(lg["jobs"]) - 1, "%d Aufträge, abweichend %d%s" % (
                    len(lg["done"]), len(schl), (" z. B. %s" % (schl[0],)) if schl else "")))
    mf = [x for x in lg["mapper"] if x[2] != 40 or x[0] != 5 + 40 * (2 * (x[1] + 1) + 2)]
    erg.append(("ng_mapper je Datensymbol 40 Zellen in 5 + 40·(Qm + 2) Takten, ho_stb = no_stb",
                not mf and s.get("N_STB_UNGLEICH", 1) == 0,
                "%d Datensymbole, abweichend %d, Takte ho_stb != no_stb %s" % (len(lg["mapper"]), len(mf), s.get("N_STB_UNGLEICH"))))
    if sz["rolle"] == "ue" and not luecke:
        offen_ = int(np.sum(((b[:, 1] != 0) | (b[:, 2] != 0)) & (b[:, 5] == 0)))
        erg.append(("PTT deckt jeden Abtastwert != 0 hinter G33 (Nachlauf %d)" % sz["ptt_tail"], offen_ == 0,
                    "%d Werte != 0 ohne PTT" % offen_))
    nsat = int(m["aus_sat"].sum())
    erg.append(("ERR tx_sat-Pulse = Sättigungen im Sollstrom", s.get("N_TXSAT", -1) == nsat,
                "ist %s soll %d" % (s.get("N_TXSAT"), nsat)))
    # Reserve des Coders: Takte von done bis zum tx_sym_start des NG_REF (dort wird das erste Datensymbol ausgewertet)
    res = []
    done = lg["done"]
    for i, (kk, q0, job) in enumerate(soll_jobs):
        if i < len(done) and job[0] in (0, 3):
            t = lg["starts"].get(rf._pos(kk, q0))
            if t is not None:
                res.append((job[1], t - done[i][0], done[i][3]))
    mess = dict(m=m, s=s, res=res, n=len(b), lg=lg, rolle=sz["rolle"])
    if sz["rolle"] == "ue":
        mess["u2"] = u2_flanken(run, m, lg)                            # C1: Messung ue_u2_akt (auch Lauf ue)
    if sz.get("sw_ops") or sz.get("tafel"):
        e2, mess["sw"] = pruefe_sw(run, m, s, lg, mess.get("u2"))      # C1: K10, K11, ERR_STATUS
        erg += e2
    if sz.get("ton_pruef"):
        e3, mess["ton"] = pruefe_ton(run, m, s, lg, None if luecke else b)    # C2: Tonsymbole (K13)
        erg += e3
    if sz.get("c3"):
        e4, mess["c3"] = pruefe_c3(run, m, s, lg, None if luecke else b)     # C3: Systemblock, Anfrage (K17)
        erg += e4
    if sz.get("sond_pruef"):
        erg += pruefe_sond(run, m, s, lg)                                   # C4.9: Sondierung (K21)
    ok = all(x[1] for x in erg)
    if not still:
        for name, okk, wert in erg:
            merke(kenn, "%s: %s" % (run["name"], name), okk, wert)
    zeile = "%-11s %s Werte=%d Takte=%d Aufträge=%d err=%s sat=%d [%.0f s]" % (
        run["name"], "PASS" if ok else "FAIL", len(b), s.get("CYCLES", -1), len(ist_jobs),
        "".join("%d:%d " % (b_, fist[b_]) for b_ in range(10) if fist[b_]).strip() or "-", nsat, sek)
    return ok, zeile, mess


# ---------------------------------------------------------------------------------------------------- C1: K10, K11
SREF_FRUEH = 135        # SREF-Ereignis frühestens 135 Abtastwerte nach Beginn von DL 0 (c1_naht.md §3, ng_rx_ctl.v:32-33)


def u2_flanken(run, m, lg):
    """ue_u2_akt: Sollflanken aus der Sendeentscheidung von U2 (rahmen_fest.schlitze) gegen die Zeilen U; Lage der
    steigenden Flanke im DL-Unterrahmen (Empfangsposition mod 4352) und Abstand zum frühesten SREF-Ereignis"""
    sz = run["sz"]
    ll, V = sz.get("latch_lead", 2), sz.get("ptt_lead", 68) + 1
    tab = rf.tafel("ue", 9, sz.get("sw_en", 0))
    q_ref = [q for q, e in enumerate(tab) if e["typ"] == rf.T_NG_REF and e["slot"] == 2 and e["first"]][0]
    q_last = [q for q, e in enumerate(tab) if e["typ"] == rf.T_NG_DATA and e["slot"] == 2 and e["last"]][0]
    soll = []
    for x in sorted(m["schlitze"], key=lambda x: x["k"]):
        if x["slot"] == 2:
            soll += [(1, rf._pos(x["k"], q_ref) - ll * rf.SYM - V), (0, rf._pos(x["k"], q_last - 1))]
    ist = [(v, pos) for v, cyc, pos, prx in lg["u2"]]
    steig = []
    for v, cyc, pos, prx in lg["u2"]:
        if v == 1:
            dl = ((prx + rf.SF_SMP // 2) % rf.SF_SMP) - rf.SF_SMP // 2        # Lage im DL-Unterrahmen (DL 0 = 0)
            steig.append(dict(pos=pos, prx=prx, dl=dl, k_dl=(prx - dl) // rf.SF_SMP, abstand=SREF_FRUEH - dl))
    fall = []
    for v, cyc, pos, prx in lg["u2"]:
        if v == 0:
            fall.append(((prx + rf.SF_SMP // 2) % rf.SF_SMP) - rf.SF_SMP // 2)
    vorlauf = sum(sz.get("vorlauf", (0, 0)))
    return dict(soll=soll, ist=ist, ok=(soll == ist), steig=steig, fall=fall, vorlauf=vorlauf, n=len(soll) // 2)


def sw_soll_folge(tr, L):
    """Naht §3: Schreibfolge des Auftrags kind 6 [(Adresse, Bit)], Bits, R (Anforderungstakte) und ausgewertete kand"""
    seq, R, nbits, kands = [], 0, 0, []
    for k_, x in enumerate((tr.get("sw") or [])[:3]):
        if x is None:
            continue
        kand, ring = rf._sw_eintrag(x)
        if not (0 <= kand < len(rf.KAND_SE) and 1 <= L <= 128):
            continue
        s0, n = rf.KAND_SE[kand]
        for jj in range(80 * n):
            i = jj % L
            seq.append((rf.SW_BASIS + 80 * s0 + jj, (ring[i // 8] >> (i % 8)) & 1))
            R += (i % 8 == 0)
        nbits += 80 * n
        kands.append(kand)
    return seq, nbits, R, kands


def pruefe_sw(run, m, s, lg, u2):
    """C1: Prüfungen des Steuerbereichs je Lauf (Rückgabe [(Name, ok, Wert)], Messwerte)"""
    sz = run["sz"]
    msz = modell_sz(sz)
    bs = sz["rolle"] == "bs"
    erg, mw = [], dict(jobs=[], ent=[])
    nfehl = sum(m["fehler"].values())
    nsat = int(m["aus_sat"].sum())
    nb, nt = s.get("N_BUDGET", -1), s.get("N_TXSAT", -1)
    if bs:
        es = lg["logs"].get(3, -1)
        erg.append(("ERR_STATUS budget/tx_sat und Pulse = Modell (Fehlerpulse %d, Sättigungen %d)" % (nfehl, nsat),
                    es >= 0 and bool(es & ERR_BUDGET) == (nfehl > 0) and bool(es & ERR_TX_SAT) == (nsat > 0) and
                    (nb > 0) == (nfehl > 0), "ERR_STATUS=0x%02x, err_budget-Pulse %d" % (es & 0xFF, nb)))
    else:
        erg.append(("Pulse err_budget/err_tx_sat = Modell (Fehlerpulse %d, Sättigungen %d)" % (nfehl, nsat),
                    (nb > 0) == (nfehl > 0) and nt == nsat, "err_budget-Pulse %d, tx_sat-Pulse %d" % (nb, nt)))
    if bs and sz.get("sw_en"):
        # Coder-Aufträge kind 6: Schreibfolge, Endstand, done_len, Takte
        st_k = {x["k"]: x for x in m["steuer"]}
        lt_c = {k_: c for k_, par, mask, c in lg["latch"] if mask == 0x1F}
        lt_e = {k_: c for k_, par, mask, c in lg["latch"] if mask == -1}       # lt-Ereignis von DL 0 (Zeile LT)
        raster = (390 if run.get("mode") == 1 else 128, sz.get("latch_lead", 2))
        fehl, n6 = [], 0
        for i, (j, (kk, q0, sj)) in enumerate(zip(lg["jobs"], m["auftraege"])):
            if j[0] != rf.K_STEUER:
                continue
            n6 += 1
            if i >= len(lg["done"]) or kk not in st_k:
                fehl.append((kk, "kein done/Modell"))
                continue
            dn = lg["done"][i]
            tr = msz["teil"][kk]
            L = int(tr.get("ring_l", rf.SW_RING))
            seq, nbits, R, kands = sw_soll_folge(tr, L)
            ist = [(a, b) for a, b, c in lg["wr"] if j[5] <= c <= dn[0]]
            endm = dict(ist)
            se = st_k[kk]["se"]
            end_ok = all(endm.get(rf.SW_BASIS + 80 * s_ + jj, -1) == int(se[s_][jj]) for s_ in se for jj in range(80))
            ok_ = (ist == seq and end_ok and dn[1] == 0 and dn[2] == nbits and dn[3] == 1 + nbits + R and
                   sorted(se) == sorted({rf.KAND_SE[c][0] + t for c in kands for t in range(rf.KAND_SE[c][1])}))
            if not ok_:
                fehl.append((kk, "ist %d/soll %d Schreibzugriffe, Folge %s, Endstand %s, err %d, len %d/%d, Takte %d/%d"
                             % (len(ist), len(seq), ist == seq, end_ok, dn[1], dn[2], nbits, dn[3], 1 + nbits + R)))
            e0, s0_ = lg["starts"].get(rf._pos(kk, 0) - rf.SYM), lg["starts"].get(rf._pos(kk, 0))
            mw["jobs"].append(dict(k=kk, L=L, kands=kands, takte=dn[3], bits=nbits, annahme=j[5], raster=raster,
                                   ab_latch=(j[5] - lt_c[kk]) if kk in lt_c else None,
                                   ab_lt=(j[5] - lt_e[kk]) if kk in lt_e else None,
                                   done_ab_lt=(dn[0] - lt_e[kk]) if kk in lt_e else None,
                                   res_eval=(e0 - dn[0]) if e0 is not None else None,
                                   res_send=(s0_ - dn[0]) if s0_ is not None else None,
                                   rechtzeitig=st_k[kk]["rechtzeitig"]))
        n_soll = len(m["steuer"])
        erg.append(("Coder kind 6: Schreibfolge = Naht §3, Endstand SE = rahmen_fest, done_len, Takte = 1 + Σ(80n + R)",
                    not fehl and n6 == n_soll, "%d Aufträge (Modell %d), abweichend %d%s" % (
                        n6, n_soll, len(fehl), (" z. B. K %d: %s" % fehl[0]) if fehl else "")))
        fr = [(j["k"], j["res_eval"], j["rechtzeitig"]) for j in mw["jobs"]]
        erg.append(("Frist kind 6: done vor der Auswertung von SE0 genau dann, wenn rahmen_fest rechtzeitig sagt",
                    all(r_ is not None and (r_ > 0) == bool(rz) for _, r_, rz in fr),
                    "%d Aufträge, rechtzeitig %d, Reserve min %s Takte" % (
                        len(fr), sum(1 for x in fr if x[2]), min([x[1] for x in fr if x[1] is not None], default="-"))))
        # Symbol-Aufträge von SREF und SE: send, cells, Typ, Art, slot
        nse, abw = 0, []
        for per in m["perioden"]:
            if per["art"] != 1 or per["k"] < sz["k_start"]:
                continue
            pos = rf._pos(per["k"], per["q"])
            o = lg["orders"].get(pos)
            nse += 1
            se_soll = per["se"] if per["se"] is not None else 0
            if (o is None or o[0] != int(per["send"]) or o[1] != int(per["zellen"]) or (o[2] >> 8) != per["typ"] or
                    (o[2] & 3) != 1 or ((o[2] >> 6) & 3) != se_soll):
                abw.append((per["k"], per["q"], o))
        mw["ent"] = (nse, len(abw))
        erg.append(("Symbol-Aufträge SREF/SE (send, cells, Typ, Art, slot) = Modell", nse > 0 and not abw,
                    "%d Aufträge, abweichend %d%s" % (nse, len(abw), (" z. B. %s" % (abw[0],)) if abw else "")))
        erg.append(("ue_u2_akt an der BS immer 0", not lg["u2"], "%d Wechsel" % len(lg["u2"])))
    if not bs and u2 is not None:
        erg.append(("K11 ue_u2_akt: Flanken = Sendeentscheidung U2 (lt-Punkt NG_REF / Auswertung letztes Symbol)",
                    u2["ok"] and u2["n"] > 0, "%d Sendungen U2, %d Flanken ist, %d soll" % (
                        u2["n"], len(u2["ist"]), len(u2["soll"]))))
        dl = [x["dl"] for x in u2["steig"]]
        ok_ = bool(dl) and max(dl) <= SREF_FRUEH - 68 and min(u2["fall"]) > SREF_FRUEH
        erg.append(("K11 ue_u2_akt steht >= 68 Abtastwerte vor dem frühesten SREF-Ereignis (DL 0 + 135) und bis danach",
                    ok_, "Anstieg bei DL 0 + %s (Vorlauf %d), Abstand min %s, Abfall frühestens DL 0 + %s" % (
                        sorted(set(dl)), u2["vorlauf"], min(SREF_FRUEH - d for d in dl) if dl else "-",
                        min(u2["fall"]) if u2["fall"] else "-")))
    return erg, mw


# ---------------------------------------------------------------------------------------------------- C2: K13
def erste_abw(ist, soll):
    """C2: Text zur ersten Abweichung zweier Folgen"""
    for i in range(max(len(ist), len(soll))):
        a = ist[i] if i < len(ist) else None
        b = soll[i] if i < len(soll) else None
        if a != b:
            return ", erste Abweichung Nr. %d: ist %s soll %s" % (i, a, b)
    return ""


def pruefe_ton(run, m, s, lg, b=None):
    """C2: Prüfungen der Tonsymbole je Lauf (c2_naht.md §2.3, §3.1, §3.2, §8 Z8); Rückgabe ([(Name, ok, Wert)],
    Messwerte). Sollwerte aus m["ton"] (ton_ablauf), Istwerte aus den Logzeilen TP, TO, SD, TS, T2, TC, LOG.
    C2.14: dazu dieselben Signale gegen den Tonteil von rahmen_fest (rf_listen), der Gegenvergleich der beiden Modelle
    (Strom und Regelfolgen) und die Zeitlagen aus dem Abtaststrom b (Zeilen pos I Q sat first ptt) und den Logzeilen."""
    sz = run["sz"]
    ta = m["ton"]
    kv, kend = run["k_von"], run["kend"]
    SF = rf.SF_SMP
    p0, p1 = kv * SF, kend * SF
    V = sz.get("ptt_lead", 68) + 1
    vl = vorlauf(sz)
    erg = []
    # Symbol-Aufträge Typ 13 (am UE nur mit ton_en; sonst ist Typ 13 LEER und es gibt keine Zeile TO)
    soll = [(b["pos"], int(b["send"]), b["ton8"], int(b["sr"]), b["srton"]) for b in ta["b"] if p0 <= b["pos"] < p1]
    ist = [x[:5] for x in lg["to"] if p0 <= x[0] < p1]
    erg.append(("Tonsymbole: Aufträge Typ 13 (send, Töne 0–7, SR, SR-Ton) = Regel §2.3", ist == soll,
                "%d ist, %d soll, davon gesendet %d%s" % (len(ist), len(soll), sum(x[1] for x in soll),
                                                          erste_abw(ist, soll))))
    # PTT-Vorschau von UL 14 und 30
    psoll = {(pe["k"], TON_SYM[pe["t"]]): int(pe["on"]) for pe in ta["p"]}
    pist = {}
    for pos, sym, on, _ in lg["tp"]:
        k, r = divmod(pos + rf.SYM + V - sym * rf.SYM, SF)
        if r == 0 and kv <= k < kend:
            pist[(k, sym)] = on
    fehl = [(k, q, pist.get((k, q)), psoll.get((k, q), 0)) for k in range(kv, kend) for q in TON_SYM
            if pist.get((k, q)) != psoll.get((k, q), 0)]
    erg.append(("PTT-Vorschau UL 14/30 (la_on am Punkt P) = Regel", not fehl,
                "%d Symbole, la_on = 1 soll %d, abweichend %d%s" % (
                    2 * (kend - kv), sum(psoll.values()), len(fehl), (" z. B. (K, Symbol, ist, soll) %s" % (fehl[0],))
                    if fehl else "")))
    # ue_sr_done, cnt_ton_tx je Tonsymbol, ue_ton_st
    sd_ist = [pos for pos, _ in lg["sd"] if p0 <= pos < p1]
    sd_soll = [x for x in ta["sd"] if p0 <= x < p1]
    tc_ist = {}
    for pos, _ in lg["tc"]:
        if p0 <= pos < p1:
            tc_ist[pos] = tc_ist.get(pos, 0) + 1
    tc_soll = {p_: n for p_, n in ta["tc"].items() if p0 <= p_ < p1}
    ts_ist = [(v, pos) for v, pos, _ in lg["ts"] if p0 <= pos < p1]
    ts_soll = [x for x in ta["ts"] if p0 <= x[1] < p1]
    erg.append(("ue_sr_done (Punkt B), cnt_ton_tx je Tonsymbol, ue_ton_st = Regel",
                sd_ist == sd_soll and tc_ist == tc_soll and ts_ist == ts_soll,
                "sr_done %d/%d, Töne %d/%d (Summe N_TON_TX %s), ue_ton_st-Wechsel %d/%d%s" % (
                    len(sd_ist), len(sd_soll), sum(tc_ist.values()), sum(tc_soll.values()), s.get("N_TON_TX"),
                    len(ts_ist), len(ts_soll), erste_abw(sorted(tc_ist.items()), sorted(tc_soll.items())) or
                    erste_abw(sd_ist, sd_soll) or erste_abw(ts_ist, ts_soll))))
    # ue_t2_akt: Flanken und Lage zum SREF-Ereignis (Naht §8 Z8)
    t2_ist = [(v, pos) for v, _, pos, _ in lg["t2"] if p0 <= pos < p1]
    t2_soll = [x for x in ta["t2"] if p0 <= x[1] < p1]
    dist, fall = [], []
    for v, _, pos, prx in lg["t2"]:
        dl = ((prx + SF // 2) % SF) - SF // 2
        (dist if v == 1 else fall).append(SREF_FRUEH - dl if v == 1 else dl)
    erg.append(("ue_t2_akt: Flanken = P von T2 / Latch-Punkt lt 63; Abstand zum SREF-Ereignis >= 272 + Vorlauf",
                t2_ist == t2_soll and all(x >= 272 + vl for x in dist) and all(x > SREF_FRUEH for x in fall),
                "%d/%d Flanken, Abstand %s (Soll >= %d), Abfall bei DL 0 + %s%s" % (
                    len(t2_ist), len(t2_soll), sorted(set(dist)) or "-", 272 + vl, sorted(set(fall)) or "-",
                    erste_abw(t2_ist, t2_soll))))
    # UE_TON gelesen am Anfang jedes Blocks: [0] sr (von ue_sr_done gelöscht), Konfiguration, [29:16] Status
    if sz.get("ton_log"):
        rf_ = [(k, lg["logs"].get(TAG_UE_TON + k), v) for k, v in ta["r"] if kv <= k < kend]
        rfehl = [x for x in rf_ if x[1] != x[2]]
        erg.append(("UE_TON gelesen ([0] sr, Konfiguration, [29:16] ue_ton_st) = Regel", rf_ and not rfehl,
                    "%d Lesungen, abweichend %d%s" % (len(rf_), len(rfehl), (" z. B. K %d: ist %s soll 0x%08x" % (
                        rfehl[0][0], "-" if rfehl[0][1] is None else "0x%08x" % rfehl[0][1], rfehl[0][2]))
                        if rfehl else "")))
    nq = len(sz.get("ton_qok", []))
    erg.append(("q_ok-Liste vollständig eingespielt", s.get("N_QOK", -1) == nq, "N_QOK %s, Liste %d" % (s.get("N_QOK"), nq)))
    # C2.14: dieselben Signale gegen den Tonteil von rahmen_fest (toene, t2_akt, cnt_ton_tx)
    rl = rf_listen(m, kv, kend)
    rd_ist = {k: lg["logs"].get(TAG_UE_TON + k) for k, _ in ta["r"] if kv <= k < kend}
    rd_rf = {k: v for k, v in rl["lesen"].items() if k in rd_ist}
    n_rf = int(m.get("cnt_ton_tx", 0))
    gitter = [(k, q) for k in range(kv, kend) for q in TON_SYM]
    vgl = [("Aufträge Typ 13", ist, rl["to"]),
           ("la_on", [pist.get(x) for x in gitter], [rl["tp"].get(x, 0) for x in gitter]),
           ("ue_sr_done", sd_ist, rl["sd"]), ("cnt_ton_tx je Symbol", tc_ist, rl["tc"]), ("ue_ton_st", ts_ist, rl["ts"]),
           ("ue_t2_akt", t2_ist, rl["t2"]), ("UE_TON gelesen", {k: rd_ist[k] for k in rd_rf}, rd_rf),
           ("Summe cnt_ton_tx", s.get("N_TON_TX", -1), n_rf)]
    fehl_rf = [n_ for n_, a_, b_ in vgl if a_ != b_]
    erg.append(("Tonsignale = rahmen_fest mit Tonteil (toene: Aufträge, la_on, sr_done, n, ton_st, t2_akt, UE_TON)",
                not fehl_rf, "Tonsymbole %d, gesendet %d, Töne %d, UE_TON-Lesungen %d, unsicher gemeldet %d%s" % (
                    len(rl["to"]), sum(x[1] for x in rl["to"]), n_rf, len(rd_rf), rl["unsicher"],
                    (", abweichend: %s" % fehl_rf) if fehl_rf else "")))
    # C2.14: Gegenvergleich der beiden Modelle (rahmen_fest mit Tonteil gegen rahmen_fest C1 + ton_fest)
    pb = m.get("pb", {})
    gs = [x for x in ("vor_i", "vor_q", "vor_sat", "aus_i", "aus_q", "aus_sat", "aus_first", "ptt")
          if x in pb and not np.array_equal(pb[x], m[x])]
    tb_l = dict(to=soll, sd=sd_soll, tc=tc_soll, ts=ts_soll, t2=t2_soll)
    gr = [x for x in ("to", "sd", "tc", "ts", "t2") if tb_l[x] != rl[x]]
    if [psoll.get(x, 0) for x in gitter] != [rl["tp"].get(x, 0) for x in gitter]:
        gr.append("tp")
    if any(rd_rf[k] != v for k, v in ta["r"] if k in rd_rf):
        gr.append("UE_TON gelesen")
    if m.get("pb_auftraege") is not None and (m["pb_auftraege"] != m["auftraege"] or m["pb_fehler"] != m["fehler"]):
        gr.append("Aufträge/Fehlerpulse")
    erg.append(("Gegenvergleich Modelle: rahmen_fest mit Tonteil = rahmen_fest C1 + ton_fest (Strom, Regelfolgen)",
                bool(pb) and not gs and not gr, "%d Werte je Spalte, abweichend Strom %s, Regel %s" % (
                    len(m["aus_i"]), gs or "-", gr or "-")))
    # C2.14: Zeitlagen der Tonsymbole: PTT vor dem Sendebeginn (Strom b), Punkt P und Annahme des Auftrags Typ 13
    #        vor dem Sendebeginn in Takten (Logzeilen TP, TO, S)
    lead, tail, p_takte, b_takte, p_abst = [], [], [], [], []
    ptt_lead, ptt_tail = sz.get("ptt_lead", 68), sz.get("ptt_tail", 0)
    an_tl = [t for t in m.get("toene", []) if kv <= t["k"] < kend and t["la_on"]]
    if b is not None and len(b):
        pt = b[:, 5]
        for t in an_tl:
            X = rf._pos(t["k"], t["q"]) - p0
            j = X - 1
            while j >= 0 and pt[j]:
                j -= 1
            e = X + rf.SYM
            while e < len(pt) and pt[e]:
                e += 1
            lead.append(X - 1 - j)
            tail.append(e - X - rf.SYM)
    tp_c = {pos: cyc for pos, sym, on, cyc in lg["tp"]}
    to_c = {x[0]: x[5] for x in lg["to"]}
    for t in m.get("toene", []):
        if not kv <= t["k"] < kend:
            continue
        X = rf._pos(t["k"], t["q"])
        st_c = lg["starts"].get(X)
        if st_c is not None and t["p_pos"] in tp_c:
            p_takte.append(st_c - tp_c[t["p_pos"]])
            p_abst.append(X - t["p_pos"])
        if st_c is not None and X in to_c:
            b_takte.append(st_c - to_c[X])
    # allein stehend: PTT genau PTT.lead davor bzw. PTT.tail danach; sonst setzt ein Nachbarsymbol die PTT fort (dann
    # mindestens eine ganze Periode mehr)
    ok_l = all(x == ptt_lead or x >= rf.SYM + ptt_lead for x in lead) and \
        all(x == ptt_tail or x >= rf.SYM + ptt_tail for x in tail) and \
        all(x == rf.SYM + ptt_lead + 1 for x in p_abst) and len(lead) == len(an_tl)
    n_iso = sum(1 for x in lead if x == ptt_lead)
    erg.append(("PTT am Tonsymbol (la_on): allein stehend PTT.lead davor / PTT.tail danach, sonst fortgesetzt; "
                "Punkt P 68 + PTT.lead + 1 davor", ok_l,
                "%d Tonsymbole mit la_on (allein stehend vorn %d), PTT davor %s, danach %s Abtastwerte, Punkt P %s "
                "Abtastwerte vor dem Sendebeginn" % (len(an_tl), n_iso, sorted(set(lead)) or "-",
                                                     sorted(set(tail)) or "-", sorted(set(p_abst)) or "-")))
    sende = [b_ for b_ in ta["b"] if b_["send"] and p0 <= b_["pos"] < p1]
    mw = dict(n=[b_["n"] for b_ in sende], label=list(ta["label"]), q_label=list(ta["q_label"]),
              qs=[(b_["label"], b_["qs"]) for b_ in ta["b"] if b_["qs"] is not None], d3=sum(b_["mit_d3"] for b_ in ta["b"]),
              dist=dist, fall=fall, vorlauf=vl, sd=len(sd_soll), gesendet=len(sende), aktiv=ton_aktiv(sz),
              p_an=sum(psoll.values()), lead=lead, tail=tail, p_takte=p_takte, b_takte=b_takte, p_abst=p_abst,
              unsicher=rl["unsicher"], rf_n=n_rf)
    return erg, mw


# ---------------------------------------------------------------------------------------------------- C3: Sollwerte
def modell_c3(run):
    """C3: Sollwerte eines Laufs sb_*/ra_* (Kopf „Sollwerte C3“): rahmen_fest (Stand C2) mit der Tafel symtab_ng4 ohne
    Art 2/3, darauf Referenz und Blocksymbole von Systemblock (BS) bzw. Anfrage (UE) nach c3_naht.md §2.2, §2.3, §7.
    Rückgabe wie rahmen_fest.rahmen, dazu bloecke = je Unterrahmen 0 im Bereich dict(k, art, aktiv, L, auftrag,
    zellen, takte, ring, bits (E Sendebits), p0)."""
    sz = run["sz"]
    kv, kend = run["k_von"], run["kend"]
    bs = sz["rolle"] == "bs"
    sw = int(sz.get("sw_cfg", sz.get("sw_en", 0)))
    t4 = sz.get("tafel") in ("ng4", "ng5")                 # C4.9: symtab_ng5 = ng4 + UL 32 (unten eingesetzt)
    ra3 = sz.get("ra3", {})
    rsz = dict(modell_sz(sz))
    rsz["sw_en"] = sw
    rsz["ton_en"] = 0
    if t4 and sw:
        rsz["tafel"] = "ng3"                                   # rahmen_fest nimmt rf.SYMTAB3 (hier: SYMTAB4_BASIS)
        if not bs and ra3:
            rsz["ra"] = dict(sz.get("ra", {}))
            rsz["ra"].update({k: (0, 0) for k in ra3})                         # Präambeln des Bursts
    alt3, alt1 = rf.SYMTAB3, rf.SYMTAB
    try:
        if t4 and sw:
            rf.SYMTAB3 = SYMTAB4_BASIS
        elif t4:
            rf.SYMTAB = SYMTAB4_ART0                           # sw_en = 0: Art 1–3 LEER, sonst symtab_ng4
        m = dict(rf.rahmen(rsz, kv, kend))
    finally:
        rf.SYMTAB3, rf.SYMTAB = alt3, alt1
    m["bloecke"] = []
    if not t4:
        return m
    # symtab_ng4 hat kein SYNCINFO (rahmen_fest stellt den Auftrag in jedem Unterrahmen 0) und kein RA_REQ (der Auftrag
    # der Anfrage ist kind 7 an q 53 statt kind 5 an q 50)
    jobs = [a for a in m["auftraege"] if not (a[2][0] == rf.K_SYNCINFO or (a[2][0] == rf.K_RACH and a[0] in ra3))]
    if not sw:
        m["auftraege"] = jobs
        return m
    SYM = rf.SYM
    P = len(m["perioden"])
    per = [dict(p) for p in m["perioden"]]
    gi = m["ng_i"].reshape(P, SYM).copy()
    gq = m["ng_q"].reshape(P, SYM).copy()
    ai = m["alt_i"].reshape(P, SYM)
    aq = m["alt_q"].reshape(P, SYM)
    vs = m["vor_sat"].reshape(P, SYM).copy()
    tag = m["tag"].reshape(P, SYM).copy()
    gs = np.zeros((P, SYM), dtype=bool)
    chg = np.zeros((P, SYM), dtype=bool)
    win = int(sz.get("win_en", 1))
    lp = int(sz.get("lp_en", 1))
    ll, cps = sz.get("latch_lead", 2), sz.get("cps", 128)
    V = 0 if bs else sz.get("ptt_lead", 68) + 1
    frist = (ll * SYM + V - SYM) * cps          # lt der Referenz bis zur Auswertung des ersten Blocksymbols (Takte)
    idx = (np.arange(SYM) + 60) % 64
    art = "SB" if bs else "RA"
    b = BLK[art]
    for k in range(kv, kend):
        if k % 8:
            continue
        tr = sz["teil"].get(k)
        if bs:
            commit = bool(tr and tr.get("commit", True))
            sb = tr.get("sb") if (commit and tr) else None
            en = k >= sz["k_start"] and k not in sz.get("aus", ())
            aktiv = bool(en and sb is not None and sb.get("valid", 1))
            L = (int(sb.get("l", 192)) & 0xFF) if sb is not None else 0
            ring = list(sb["ring"]) if sb is not None else []
            auftrag = aktiv and L != 0
        else:
            r3 = ra3.get(k)
            aktiv = k >= sz["k_start"] and r3 is not None
            L = (int(r3.get("l", 102)) & 0x7F) if r3 is not None else 0
            ring = list(r3["ring"]) if r3 is not None else []
            auftrag = aktiv
        assert not any(kk == k for kk, _ in sz.get("flush", [])), "Flush im Unterrahmen 0 eines Blocks nicht nachgebildet"
        assert not any(kk == k and b["q0"] <= q <= b["q0"] + b["n"] for kk, q in sz.get("rueckzug", [])), \
            "zurückgezogener Auftrag an einem Blocksymbol nicht nachgebildet"
        takte = blk_takte(L, b["e"]) if auftrag else 0
        if auftrag and not rf._frist_ok("Auftrag kind 7 %s K %d" % (art, k), takte, frist):
            raise ValueError("verspäteter Auftrag kind 7 (K %d) nicht nachgebildet" % k)
        zellen = auftrag and L != 0
        bits = blk_bits(ring, L, b["e"]) if zellen else None
        if auftrag:
            jobs.append((k, b["q0"], (K_BLOCK, 0, 0, 0, b["slot"])))
        p0 = (k - kv) * 64 + b["q0"]
        m["bloecke"].append(dict(k=k, art=art, aktiv=aktiv, L=L, auftrag=auftrag, zellen=zellen, takte=takte,
                                 ring=ring, bits=bits, p0=p0))
        for i in range(b["n"] + 1):
            per[p0 + i].update(typ=rf.T_NG_REF if i == 0 else rf.T_NG_DATA, art=b["art"], send=aktiv,
                               zellen=bool(zellen and i > 0), zeile=(i - 1) if (aktiv and i > 0) else None, blk=art)
        if not aktiv:
            continue
        for pp in (p0 - 1, p0 + b["n"] + 1):
            e = m["perioden"][pp]
            assert not (e["send"] and e["typ"] in (rf.T_NG_REF, rf.T_NG_DATA)), "NG-Symbol neben einem Block (K %d)" % k
        assert not gi[p0:p0 + b["n"] + 1].any() and not gq[p0:p0 + b["n"] + 1].any(), "NG-Spur im Block nicht leer"
        assert gi[p0 + b["n"] + 1, 0] == 0 and gq[p0 + b["n"] + 1, 0] == 0
        xs = [rf.ng_symbol(True)]
        for n in range(b["n"]):
            if zellen:
                zi, zq = rf.se_zellen(bits[80 * n: 80 * n + 80])          # Zelle c = Sendebit 80n + 2c (I), + 1 (Q)
                xs.append(rf.ng_symbol(False, n, zi, zq))               # Pilotzeile n (Zähler m)
            else:
                xs.append(rf.ng_symbol(False, n))
        vor = (np.zeros(64, dtype=np.int64), np.zeros(64, dtype=np.int64))
        for i, x in enumerate(xs):
            p = p0 + i
            for g, xc, vc in ((gi, x[0], vor[0]), (gq, x[1], vor[1])):
                roh = sf.fx_trunc0(xc[idx], 8)
                if win:
                    roh[0] = sf.fx_trunc0(xc[60] + vc[0], 9)
                g[p] = sf.sat(roh, 16)
                gs[p] |= roh != sf.sat(roh, 16)
            chg[p] = True
            vor = x
        if win:                                                         # Auslauf auf Abtastwert 0 der Folgeperiode
            p = p0 + b["n"] + 1
            for g, vc in ((gi, vor[0]), (gq, vor[1])):
                r1 = sf.fx_trunc0(vc[0], 9)
                g[p, 0] = sf.sat(r1, 16)
                gs[p, 0] |= bool(r1 != sf.sat(r1, 16))
            chg[p, 0] = True
        tag[p0, 0] = 1                                                  # tx_first an der Referenz
    # C4.9: Sondiersymbole (UL 32, c4_naht.md §2.2, §5.1): Referenz wie Typ 11 (rf.ng_symbol(True)), ohne tx_first; UL 31
    # C4.9: und 33 sind LEER, das Fenster beginnt mit dem halben Wert und läuft auf Abtastwert 0 von UL 33 aus
    for k in sond_gesendet(sz, kv, kend):
        p0 = (k - kv) * 64 + SOND_SYM
        for pp in (p0 - 1, p0 + 1):
            assert not per[pp]["send"], "Sendesymbol neben der Sondierung (K %d)" % k
        assert not gi[p0 - 1:p0 + 2].any() and not gq[p0 - 1:p0 + 2].any(), "NG-Spur an UL 31 … 33 nicht leer"
        per[p0].update(typ=14, send=True, zellen=False, zeile=None)
        x = rf.ng_symbol(True)
        for g, xc in ((gi, x[0]), (gq, x[1])):
            roh = sf.fx_trunc0(xc[idx], 8)
            if win:
                roh[0] = sf.fx_trunc0(xc[60], 9)
            g[p0] = sf.sat(roh, 16)
            gs[p0] |= roh != sf.sat(roh, 16)
        chg[p0] = True
        if win:
            for g, xc in ((gi, x[0]), (gq, x[1])):
                r1 = sf.fx_trunc0(xc[0], 9)
                g[p0 + 1, 0] = sf.sat(r1, 16)
                gs[p0 + 1, 0] |= bool(r1 != sf.sat(r1, 16))
            chg[p0 + 1, 0] = True
    si = ai + gi
    sq = aq + gq
    ov = (si != sf.sat(si, 16)) | (sq != sf.sat(sq, 16))
    vs[chg] = ((vs[chg] != 0) | gs[chg] | ov[chg]).astype(np.int64)
    vi = sf.sat(si, 16).reshape(-1)
    vq = sf.sat(sq, 16).reshape(-1)
    vs = vs.reshape(-1)
    tag = tag.reshape(-1)
    if lp:                                                              # G33 wie rahmen_fest.rahmen
        h = sf.g33()
        N = len(vi)
        ys = []
        ysat = None
        for v_ in (vi, vq):
            acc = np.zeros(N, dtype=np.int64)
            for kk in range(sf.N_G33):
                acc[kk:] += h[kk] * v_[:N - kk]
            y = sf.rshr(acc, sf.F_G33)
            s_ = (y != sf.sat(y, 16))
            ysat = s_ if ysat is None else (ysat | s_)
            ys.append(sf.sat(y, 16))
        oi = np.concatenate([[0], ys[0][:-1]])
        oq = np.concatenate([[0], ys[1][:-1]])
        osat = np.concatenate([[0], ysat[:-1].astype(np.int64)])
        ofirst = np.concatenate([[0], tag[:-1]])
    else:
        oi, oq, osat, ofirst = vi.copy(), vq.copy(), vs.copy(), tag.copy()
    ptt = np.zeros(len(vi), dtype=np.int64)
    if not bs:                                                          # PTT wie rahmen_fest.rahmen (ohne Töne)
        an = np.array([1 if (p_["send"] and ((p_["typ"] != 0 and p_["typ"] <= 9) or p_["typ"] in (11, 12, 14))) else 0
                       for p_ in per], dtype=np.int64)
        an_v = np.concatenate([[0], an[:-1]])
        an_n = np.concatenate([an[1:], [0]])
        S = an | (an_v & an_n)
        lead, tail = sz.get("ptt_lead", 68), sz.get("ptt_tail", 0)
        for p in np.nonzero(S)[0]:
            a = max(0, p * SYM - lead)
            e = min(len(ptt), p * SYM + SYM - 1 + tail + 1)
            ptt[a:e] = 1
    m.update(vor_i=vi, vor_q=vq, vor_sat=vs, tag=tag, aus_i=oi, aus_q=oq, aus_sat=osat, aus_first=ofirst, ptt=ptt,
             perioden=per, ng_i=gi.reshape(-1), ng_q=gq.reshape(-1),
             auftraege=sorted(jobs, key=lambda a: (a[0], a[1])))
    return m


# ---------------------------------------------------------------------------------------------------- C3: K17
def u1_flanken(run, m, lg):
    """C3: ue_u1_akt: Sollflanken aus der Sendeentscheidung von U1 (rahmen_fest.schlitze; Anstieg am lt-Punkt der
    Referenz UL 15, Abfall an der Auswertung des letzten Symbols UL 28) gegen die Zeilen U1; Abstand des Anstiegs vor
    DL K/49 in Empfangslage (Naht §4.1: 205 + Vorlauf)"""
    sz = run["sz"]
    ll, V = sz.get("latch_lead", 2), sz.get("ptt_lead", 68) + 1
    q_ref, q_last = U1_SYM
    soll = []
    for x in sorted(m["schlitze"], key=lambda x: x["k"]):
        if x["slot"] == 1:
            soll += [(1, rf._pos(x["k"], q_ref) - ll * rf.SYM - V), (0, rf._pos(x["k"], q_last - 1))]
    ist = [(v, pos) for v, cyc, pos, prx in lg["u1"]]
    abst = [(49 * rf.SYM - prx) % rf.SF_SMP for v, cyc, pos, prx in lg["u1"] if v == 1]
    vl = sum(sz.get("vorlauf", (0, 0)))
    return dict(soll=soll, ist=ist, ok=(soll == ist), n=len(soll) // 2, abst=abst, vorlauf=vl)


_RF_C3 = {}


def rf_c3(run):
    """C3.12: Sollwerte eines Laufs sb_*/ra_* aus rahmen_fest mit dessen C3-Teil (Arbeitspaket C3.4; Schalter c3,
    tafel "ng4", teil[K]["sb"], ra3 wie in diesem Prüfstand) – unabhängig von modell_c3; einmal je Lauf gerechnet"""
    n_ = run.get("modell", run["name"])
    if n_ not in _RF_C3:
        _RF_C3[n_] = rf.rahmen(modell_sz(run["sz"]), run["k_von"], run["kend"])
    return _RF_C3[n_]


def pruefe_rf_c3(run, s, lg, b):
    """C3.12 (Plan §5.3, Zeile C3.12: „Sendestrom mit Systemblock und Anfrage = rahmen_fest“): RTL gegen rahmen_fest C3
    – Abtaststrom I/Q, Sättigung, tx_first, PTT, Coder-Aufträge, Fehlerpulse, Takte der Aufträge kind 7, cnt_sb_tx und
    (UE) die Flanken von ue_u1_akt; Rückgabe (Name, ok, Wert)"""
    r = rf_c3(run)
    name = "RTL = rahmen_fest C3 (C3.4): Abtaststrom, Merker, PTT, Aufträge, Fehlerpulse, Takte kind 7, cnt_sb_tx, U1"
    if b is None or len(b) != len(r["aus_i"]):
        return (name, False, "nicht verglichen (Lücke oder Länge %s/%d)" % (None if b is None else len(b), len(r["aus_i"])))
    n_io = int(np.sum((b[:, 1] != r["aus_i"]) | (b[:, 2] != r["aus_q"])))
    n_mk = int(np.sum((b[:, 3] != r["aus_sat"]) | (b[:, 4] != r["aus_first"]) | (b[:, 5] != r["ptt"])))
    jobs_ok = [tuple(j[:5]) for j in lg["jobs"]] == [tuple(j[2]) for j in r["auftraege"]]
    f_ok = all(s.get("N_ERRVEC%d" % b_, -1) == r["fehler"][b_] for b_ in range(10))
    t7_ist = [dn[3] for j, dn in zip(lg["jobs"], lg["done"]) if j[0] == K_BLOCK]
    t7_soll = [x["takte"] for x in r.get("bloecke", []) if x["auftrag"]]
    sb_ok = s.get("N_SB_TX", -1) == r.get("cnt_sb_tx", 0)
    u1_ist = [(v, pos) for v, cyc, pos, prx in lg["u1"]]
    u1_soll = sorted([(1, a_) for a_, _ in r.get("u1_akt", [])] + [(0, e_) for _, e_ in r.get("u1_akt", [])],
                     key=lambda x: (x[1], x[0]))
    u1_ok = u1_ist == u1_soll
    ok = n_io == 0 and n_mk == 0 and jobs_ok and f_ok and t7_ist == t7_soll and sb_ok and u1_ok
    return (name, ok, "%d Werte, I/Q abweichend %d, Merker/PTT abweichend %d; Aufträge %s (%d); Fehlerpulse %s; Takte kind 7 "
            "%s (Modell %s); cnt_sb_tx %s (Modell %s); ue_u1_akt %d Flanken (Modell %d) %s" % (
                len(b), n_io, n_mk, "gleich" if jobs_ok else "ANDERS", len(r["auftraege"]), "gleich" if f_ok else "ANDERS",
                t7_ist, t7_soll, s.get("N_SB_TX"), r.get("cnt_sb_tx", 0), len(u1_ist), len(u1_soll),
                "gleich" if u1_ok else "ANDERS"))


def pruefe_c3(run, m, s, lg, b=None):
    """C3: Prüfungen von Systemblock bzw. Anfrage je Lauf (Rückgabe [(Name, ok, Wert)], Messwerte)"""
    sz = run["sz"]
    bs = sz["rolle"] == "bs"
    erg, mw = [], dict(jobs=[], u1=None, bloecke=[])
    if not sz.get("sond_pruef"):                                          # C4.9: rahmen_fest kennt keine Sondierung
        erg.append(pruefe_rf_c3(run, s, lg, b))                           # C3.12: gegen rahmen_fest C3 (C3.4)
    bl = m.get("bloecke", [])
    art = BLK["SB" if bs else "RA"]
    if not (sz.get("tafel") in ("ng4", "ng5") and int(sz.get("sw_cfg", sz.get("sw_en", 0)))):    # C4.9: + ng5
        # Gegenprobe (sw_en = 0 bzw. Tafel ohne Art 2/3): kein Auftrag kind 7, kein cnt_sb_tx, alle Symbol-Aufträge der
        # Lagen des Blocks mit Art 0 (LEER bzw. der Eintrag von symtab_ng3)
        n7 = sum(1 for j in lg["jobs"] if j[0] == K_BLOCK)
        arten = [lg["orders"].get(rf._pos(k, art["q0"] + i), (0, 0, 0))[2] & 3
                 for k in range(run["k_von"], run["kend"]) if k % 8 == 0 for i in range(art["n"] + 1)]
        erg.append(("Gegenprobe: kein Auftrag kind 7, cnt_sb_tx 0, Aufträge an den Lagen des Blocks mit Art 0",
                    n7 == 0 and s.get("N_SB_TX", -1) == 0 and not any(arten) and len(arten) > 0,
                    "kind 7: %d, cnt_sb_tx %s, Aufträge %d, davon Art != 0: %d" % (
                        n7, s.get("N_SB_TX"), len(arten), sum(1 for a in arten if a))))
        return erg, mw
    # Coder kind 7: Schreibfolge, done_len, Takte, done vor der Auswertung des ersten Blocksymbols
    soll7 = [b for b in bl if b["auftrag"]]
    fehl, n7 = [], 0
    for i, j in enumerate(lg["jobs"]):
        if j[0] != K_BLOCK:
            continue
        n7 += 1
        if n7 > len(soll7) or i >= len(lg["done"]):
            fehl.append((-1, "kein Modell/done"))
            continue
        b = soll7[n7 - 1]
        dn = lg["done"][i]
        E = art["e"] if b["L"] else 0
        seq = [(BLK_BASIS + jj, int(b["bits"][jj])) for jj in range(E)] if b["L"] else []
        ist = [(a, x) for a, x, c in lg["wb"] if j[5] <= c <= dn[0]]
        t_eval = lg["starts"].get(rf._pos(b["k"], art["q0"]))      # tx_sym_start der Referenz: Auswertung Blocksymbol 0
        res = (t_eval - dn[0]) if t_eval is not None else None
        ok_ = (ist == seq and dn[1] == 0 and dn[2] == E and dn[3] == b["takte"] and j[3] == 0 and j[4] == art["slot"]
               and res is not None and res > 0)
        if not ok_:
            fehl.append((b["k"], "Schreibzugriffe %d/%d, Folge %s, err %d, len %d/%d, Takte %d/%d, Schlitz %d, Reserve %s" %
                         (len(ist), len(seq), ist == seq, dn[1], dn[2], E, dn[3], b["takte"], j[4], res)))
        mw["jobs"].append(dict(k=b["k"], art=b["art"], L=b["L"], takte=dn[3], reserve=res,
                               raster=390 if run.get("mode") == 1 else 128))
    erg.append(("Coder kind 7: Bitspeicher[10240 + j] = Ring[j mod L], done_len = E, Takte = 1 + E + R, done vor der "
                "Auswertung des ersten Blocksymbols", not fehl and n7 == len(soll7),
                "%d Aufträge (Modell %d), abweichend %d%s" % (n7, len(soll7), len(fehl),
                                                             (" z. B. K %d: %s" % fehl[0]) if fehl else "")))
    # Symbol-Aufträge von Referenz und Blocksymbolen
    n_o, abw = 0, []
    for b in bl:
        for i in range(art["n"] + 1):
            o = lg["orders"].get(rf._pos(b["k"], art["q0"] + i))
            n_o += 1
            if (o is None or o[0] != int(b["aktiv"]) or o[1] != int(b["zellen"] and i > 0) or
                    (o[2] >> 8) != (rf.T_NG_REF if i == 0 else rf.T_NG_DATA) or (o[2] & 3) != art["art"]):
                abw.append((b["k"], art["q0"] + i, o))
    erg.append(("Symbol-Aufträge Referenz/Blocksymbole (send, cells, Typ, Art %d) = Modell" % art["art"],
                n_o > 0 and not abw, "%d Aufträge, abweichend %d%s" % (n_o, len(abw), (" z. B. %s" % (abw[0],)) if abw else "")))
    mw["bloecke"] = [(b["k"], b["aktiv"], b["L"], b["zellen"]) for b in bl]
    if bs:
        n_soll = sum(1 for b in bl if b["zellen"])
        lagen = sorted(pos for pos, cyc in lg["sb"])
        ks = sorted(b["k"] for b in bl if b["zellen"])
        lage_ok = (len(lagen) == len(ks) and
                   all(rf._pos(k, 57) <= p < rf._pos(k, 58) for k, p in zip(ks, lagen)))
        erg.append(("cnt_sb_tx: ein Puls je Systemblock mit Zellen, mit dem Auftrag von Symbol 58 (in Symbol 57)",
                    s.get("N_SB_TX", -1) == n_soll and lage_ok, "ist %s soll %d, Lagen %s" % (
                        s.get("N_SB_TX"), n_soll, [p % rf.SF_SMP for p in lagen])))
        erg.append(("ue_u1_akt und ue_ra_done an der BS immer 0", not lg["u1"] and s.get("N_RA_DONE", -1) == 0,
                    "%d Wechsel, %s Pulse" % (len(lg["u1"]), s.get("N_RA_DONE"))))
    else:
        n_ra = sum(1 for b in bl if b["auftrag"])
        erg.append(("ue_ra_done je Anfrage (Annahme des Auftrags kind 7 Schlitz 3), cnt_sb_tx am UE 0",
                    s.get("N_RA_DONE", -1) == n_ra and s.get("N_SB_TX", -1) == 0,
                    "ue_ra_done %s (soll %d), cnt_sb_tx %s" % (s.get("N_RA_DONE"), n_ra, s.get("N_SB_TX"))))
        u1 = u1_flanken(run, m, lg)
        mw["u1"] = u1
        erg.append(("ue_u1_akt: Flanken = Sendeentscheidung U1 (lt-Punkt Referenz / Auswertung letztes Symbol)",
                    u1["ok"] and u1["n"] > 0, "%d Sendungen U1, %d Flanken ist, %d soll" % (
                        u1["n"], len(u1["ist"]), len(u1["soll"]))))
        erg.append(("ue_u1_akt steigt 205 + Vorlauf Abtastwerte vor DL K/49 (Empfangslage, Naht §4.1)",
                    bool(u1["abst"]) and all(a == 205 + u1["vorlauf"] for a in u1["abst"]),
                    "Abstand %s, Vorlauf %d" % (sorted(set(u1["abst"])), u1["vorlauf"])))
    return erg, mw


# ---------------------------------------------------------------------------------------------------- C3: K18, K19
def k18_vektoren():
    """C3: Prüfvektoren der Naht §15 ohne RTL (tbv_fest), Tafeln perm_K (§10 Nr. 5), Registerwerte, Takte kind 7"""
    for i, v in enumerate(VEK_SB):
        n = sb_nutz(*v["felder"])
        blk, rb = t3_block_ring(n, "SB")
        merke("K18", "Systemblock Vektor %d (Naht §15 Nr. 2): Nutzbits, CRC16, Block, Ring 192 bit (tbv_fest)" % (i + 1),
              n == v["n"] and blk == v["block"] and (blk & 0xFFFF) == v["crc"] and rb == hexbytes(v["ring"]),
              "n 0x%012X, Block 0x%016X, Ring %s" % (n, blk, " ".join("%02x" % x for x in rb)))
    for i, v in enumerate(VEK_RA):
        n = ra_nutz(v["kennung"], v["anlass"])
        blk, rb = t3_block_ring(n, "RA")
        merke("K18", "Anfrage Vektor %d (Naht §15 Nr. 3): Nutzbits, CRC8, Block, Ring 102 bit (tbv_fest)" % (i + 1),
              n == v["n"] and blk == v["block"] and (blk & 0xFF) == v["crc"] and rb == hexbytes(v["ring"]),
              "n 0x%07X, Block 0x%09X, Ring %s" % (n, blk, " ".join("%02x" % x for x in rb)))
    for i, v in enumerate(VEK_SW):
        blk, rb = t3_block_ring(v["n"], "SW", v["kennung"])
        merke("K18", "Steuerwort T3 Vektor %d (Naht §15 Nr. 1): Block, Ring 108 bit (tbv_fest, steuerblock)" % (i + 1),
              blk == v["block"] == rf.steuerblock(v["n"], v["kennung"]) and rb == hexbytes(v["ring"]),
              "Block 0x%09X, Ring %s" % (blk, " ".join("%02x" % x for x in rb)))
    for K, a in ((36, "SW"), (64, "SB"), (34, "RA")):
        perm = [int(x) for x in tv.TBV_PERM[a]]
        summe = sum(perm[c] * (c + 1) for c in range(3 * K)) % 65521
        merke("K18", "perm_%d (Naht §10 Nr. 5): Ringplatz von Kodebit k des Stroms i = perm[k] + i·K, Prüfsumme §15 Nr. 4" % K,
              tuple(perm[:K]) == VEK_PERM[K] and all(perm[i * K + k] == VEK_PERM[K][k] + i * K
                                                     for i in range(3) for k in range(K)) and summe == VEK_PERM_SUMME[K],
              "Prüfsumme %d (Naht %d)" % (summe, VEK_PERM_SUMME[K]))
    al3 = dict(ring_l=SW_RING_T3, sw=[dict(kand=4, ring=[0] * 16)])
    w1, w0, r = sw_tab_wert(dict(al3, sb=dict(valid=1, l=192))), sw_tab_wert(al3), ra_reg_wert(102)
    merke("K18", "Registerwerte (Naht §15 Nr. 5): SW_TAB0 mit AL3 und Systemblock 0xC06C100C, ohne 0x006C000C, 0x084 = "
          "0x00010066", (w1, w0, r) == (0xC06C100C, 0x006C000C, 0x00010066), "0x%08X, 0x%08X, 0x%08X" % (w1, w0, r))
    t = (blk_takte(192, 720), blk_takte(102, 320), 1 + 240 + sum(1 for j in range(240) if (j % 108) % 8 == 0))
    merke("K18", "Takte kind 7 = 1 + E + R (Naht §7, Y7): Systemblock 811, Anfrage 362; AL3-Wort mit L = 108: 272",
          t == (811, 362, 272), "%d / %d / %d" % t)


def k19_tafel():
    """C3: symtab_ng4 gegen Naht §2.1 und, wenn schon erzeugt, gegen ng/rtl/rom/symtab_ng4.hex; Rückgabe Textzeilen"""
    alt_ok = all(SYMTAB3[t_ * 64 + q_] == a_ for (t_, q_), (a_, _) in SYMTAB4_AENDERUNG.items())
    diff = [a for a in range(256) if SYMTAB4[a] != SYMTAB3[a]]
    art = [(a // 64, a % 64, SYMTAB4[a]) for a in range(256) if SYMTAB4[a] & 3 >= 2]
    form = all(((w >> 8) in (11, 12)) and ((w >> 6) & 3) == 0 and (((w >> 8) == 11) == bool(w & 8)) for _, _, w in art)
    lage = (sorted((t_, q_) for t_, q_, _ in art) == [(1, q) for q in range(49, 59)] + [(3, q) for q in range(53, 58)]
            and all(bool(w & 4) == ((t_, q_) in ((1, 58), (3, 57))) for t_, q_, w in art))
    merke("K19", "symtab_ng4 = symtab_ng3 mit genau 25 Worten (Naht §2.1), Art 2 an DL-SF0 49 … 58, Art 3 an UL-SF0 "
          "53 … 57 (Typ 11 first / 12, slot 0, last am Ende)", alt_ok and len(diff) == 25 == len(SYMTAB4_AENDERUNG)
          and form and lage, "geänderte Worte %d, alte Werte wie Naht: %s, Form %s, Lage %s" % (len(diff), alt_ok, form, lage))
    w = lies_hex(os.path.join(RTL, "rom", "symtab_ng4.hex"))
    if w is None:
        return ["symtab_ng4: ng/rtl/rom/symtab_ng4.hex liegt noch nicht vor (Generator C3.4) – nicht verglichen; der "
                "Prüfstand lädt die Tafel aus SYMTAB4 (Naht §2.1)."]
    merke("K19", "ng/rtl/rom/symtab_ng4.hex (C3.4) = symtab_ng4 (Naht §2.1)", w == SYMTAB4,
          "%d Worte, abweichend %d" % (len(w), sum(1 for a, b in zip(w, SYMTAB4) if a != b) + abs(len(w) - 256)))
    return []


# ---------------------------------------------------------------------------------------------------- K1, K2
def k1_lint():
    for wurzel, datei in (("ng_top", os.path.join(RTL, "ng_top.v")), ("ng_tx_top", os.path.join(RTL, "ng_tx_top.v")),
                          ("hnap_top_bd", os.path.join(FN, "board", "hnap_top_bd.v"))):
        rc, aus, _ = lauf(["verilator", "--lint-only", "-Wall", "-y", RTL, "-y", FRTL, "--top-module", wurzel, datei],
                          os.path.join(LOG, "lint_%s.log" % wurzel))
        merke("K1", "lint %s mit Untermodulen (verilator -Wall)" % wurzel, rc == 0 and aus.strip() == "",
              "rc=%d, Meldungen=%d Zeilen" % (rc, len(aus.strip().splitlines())))


def k2_modell():
    rc, aus, sek = lauf([sys.executable, os.path.join(NG, "sim", "rahmen_fest.py"), "--selbsttest"],
                        os.path.join(LOG, "rahmen_selbsttest.log"), env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    z = aus.strip().splitlines()
    merke("K2", "rahmen_fest --selbsttest", rc == 0 and z and z[-1].startswith("RAHMEN_FEST PASS"),
          "%s, %.1f s" % (z[-1] if z else "?", sek))


# ---------------------------------------------------------------------------------------------------- Mutanten
MUTANTEN = [
    ("ng_tx_coder", "Bankbasis 4159", "localparam [13:0] BANK1 = 14'd4160;", "localparam [13:0] BANK1 = 14'd4159;"),
    ("ng_tx_coder", "ns_last ein Bit zu früh", "assign ns_last  = (nr_cnt_r == nr_last_r);",
     "assign ns_last  = (nr_cnt_r == nr_last_r - 13'd1);"),
    ("ng_tx_coder", "E-1 für Qm 6 falsch", "e_m1 = 13'd3119;", "e_m1 = 13'd3118;"),
    ("ng_tx_coder", "Leser ohne Rücksetzen am ersten Datensymbol",
     "                    nr_addr_r <= ns_bank ? BANK1 : 14'd0;\n", "                    nr_addr_r <= nr_addr_r;\n"),
    ("ng_tx_coder", "Schreibadresse zählt mit dem Eingang",
     "else if (w_valid_r & data_r)\n                lw_addr_r <= lw_addr_r + 14'd1;",
     "else if (w_in_valid & data_r)\n                lw_addr_r <= lw_addr_r + 14'd1;"),
    ("ng_tx_coder", "rv nicht an ng_ldpc_enc", ".job_rv    (rv_r),", ".job_rv    (2'd0),"),
    ("ng_tx_ctl", "Stufe aus den falschen Deskriptorbits", "wire [3:0] c_stufe = c_desc[6:3];",
     "wire [3:0] c_stufe = c_desc[7:4];"),
    ("ng_tx_ctl", "erstes Datensymbol = first_of_slot (Vorlage)",
     "wire       e_cfirst  = e_ng ? ((e_type == T_NG_DATA) && ng_first_r) : e_first;",
     "wire       e_cfirst  = e_first;"),
    ("ng_tx_ctl", "BS sendet leere Schlitze nicht",
     "wire       e_send    = role_tx ? e_sent_ue : en_r[e_par];",
     "wire       e_send    = role_tx ? e_sent_ue : (en_r[e_par] && !(e_ng && !e_has));"),
    ("ng_tx_ctl", "Bank bleibt nach zurückgezogenem letzten Auftrag belegt",
     "                if (ord_v_r && ord_last_r)", "                if (1'b0)"),
    ("ng_tx_ctl", "Stufe 15 gilt als gültig", "wire       c_dok   = c_dval && (c_stufe != 4'd15);",
     "wire       c_dok   = c_dval;"),
    ("ng_tx_top", "Weiche schaltet um statt zu addieren (Auslauf verdrängt alten Abtastwert 0)",
     "wire signed [16:0] sm_i   = {ho_i[15], ho_i} + {no_i[15], no_i};",
     "wire signed [16:0] sm_i   = (no_i != 16'sd0) ? {no_i[15], no_i} : {ho_i[15], ho_i};"),
    ("ng_tx_top", "Sättigungsmerker des NG-Senders fehlt", "wire               mx_sat = ho_sat | no_sat | sm_ovi | sm_ovq;",
     "wire               mx_sat = ho_sat | sm_ovi | sm_ovq;"),
    ("ng_tx_top", "win_en und lp_en vertauscht", ".tb_stb(tb_stb), .sym_start(tx_sym_start), .win_en(win_en),",
     ".tb_stb(tb_stb), .sym_start(tx_sym_start), .win_en(lp_en),"),
    ("ng_tx_top", "tx_first nicht durchgereicht", ".in_tag(no_first),", ".in_tag(1'b0),"),
]


# C1 (K12): Mutanten auf den Wegen des Steuerbereichs; jeder Anker steht genau einmal in seiner Datei
MUTANTEN_C1 = [
    ("ng_tx_coder", "Ringadresse im TXMEM ohne Eintrag k",
     "assign txm_idx  = sw_act_r ? {3'b111, sw_k_r, sw_i_r[6:3]} : idx_r;",
     "assign txm_idx  = sw_act_r ? {3'b111, 2'b00, sw_i_r[6:3]} : idx_r;"),
    ("ng_tx_coder", "Ringbereich ab Byte 384 statt 448",
     "assign txm_idx  = sw_act_r ? {3'b111, sw_k_r, sw_i_r[6:3]} : idx_r;",
     "assign txm_idx  = sw_act_r ? {3'b110, sw_k_r, sw_i_r[6:3]} : idx_r;"),
    ("ng_tx_coder", "Schreibbasis SE1 9809 statt 9728 + 80",
     "3'd1:    sw_wa0 = SW_BASIS + 14'd80;", "3'd1:    sw_wa0 = SW_BASIS + 14'd81;"),
    ("ng_tx_coder", "Leser SE2 auf der Basis von SE1 (9728 + 80 statt + 160)",
     "2'd2:    sw_se0 = SW_BASIS + 14'd160;", "2'd2:    sw_se0 = SW_BASIS + 14'd80;"),
    ("ng_tx_coder", "Überdeckung: nächster Eintrag schreibt ohne eigene Startadresse weiter",
     "                        sw_wa_r <= sw_wa0(sw_kandn);", "                        sw_wa_r <= sw_wa_r + 14'd1;"),
    ("ng_tx_ctl", "Überdeckung ohne Eintrag 0",
     "((c_swv[3]  ? se_of(c_swv[2:0])  : 3'b000) |", "(3'b000 |"),
    ("ng_ofdm_tx", "Pilotzeile des SE aus dem Zähler m statt aus dem slot-Feld",
     "jm_r   <= {2'b00, job_ent[7:6]};", "jm_r   <= mcnt_r;"),
    ("ng_tx_ctl", "SE ohne Zellen wird nicht gesendet (Piloten nicht immer)",
     "wire       e_send    = role_tx ? e_sent_ue : en_r[e_par];",
     "wire       e_send    = role_tx ? e_sent_ue : (en_r[e_par] && !(e_sw && !e_has && (e_type == T_NG_DATA)));"),
    ("ng_tx_ctl", "SREF nur mit Steuerwort",
     "wire       e_send    = role_tx ? e_sent_ue : en_r[e_par];",
     "wire       e_send    = role_tx ? e_sent_ue : (en_r[e_par] && !(e_sw && (e_type == T_NG_REF) && "
     "!(|sd_se_r[4 * e_par +: 3])));"),
    ("ng_tx_coder", "ns_last beim SE nach 80 Bit", "nr_last_r <= 13'h1FFF;", "nr_last_r <= 13'd79;"),
    ("ng_tx_coder", "Bitfolge im Ringbyte gespiegelt", "wire        sw_bit   = txm_byte[sw_i_r[2:0]];",
     "wire        sw_bit   = txm_byte[3'd7 - sw_i_r[2:0]];"),
    ("ng_tx_coder", "Ring ohne Umlauf (j statt j mod L)",
     "(sw_i_r == (sw_l_r - 7'd1)) ? 7'd0 : (sw_i_r + 7'd1)", "(sw_i_r + 7'd1)"),
    ("ng_tx_ctl", "verspäteter Auftrag kind 6 wird an SE0 nicht verworfen",
     "wire       tx_swkill = tx_eval && e_sw && e_first && !e_coded;", "wire       tx_swkill = 1'b0;"),
    ("ng_tx_ctl", "AL3 ohne SE2", "3'd4:    se_of = 3'b111;", "3'd4:    se_of = 3'b011;"),
    ("ng_tx_ctl", "Auftrag kind 6 auch ohne gültigen Eintrag",
     "cq_push = en_r[c_par] && c_sw_any;", "cq_push = en_r[c_par];"),
]


# C2 (K16): Mutanten auf den Wegen der Töne; jeder Anker steht genau einmal in seiner Datei. Nicht aufgenommen, weil
#     sie mit dem Prüfstand gleichwertig sind: "ok bei B von T2 nicht gelöscht" (Ereignis A löscht ok ohnehin), "Art F
#     löscht z[1:0] nach T1 nicht" (F sendet in T2 nie), "UE_TON am Punkt B statt P" (die Software schreibt nur im
#     Block), "tx_quiet ohne Tonmerker" (keine Zeitsprünge in den Läufen), "n > 8 zugelassen" (die Regel erzeugt <= 5).
MUTANTEN_C2 = [
    ("ng_ofdm_tx", "Amplitude A_(n-1) statt A_n", "wire [23:0]  amp_w    = ton_rom[{3'b100, j_n}];",
     "wire [23:0]  amp_w    = ton_rom[{3'b100, j_n - 4'd1}];"),
    ("ng_ofdm_tx", "Imaginärteil des Tons 0", "f_im_r  <= t_set ? amp_r : 22'sd0;", "f_im_r  <= 22'sd0;"),
    ("ng_ofdm_tx", "SR-Ton nicht gesetzt", "(tsr_r && (tw_nx[5:0] == tsrt_r)));", "(1'b0 && (tw_nx[5:0] == tsrt_r)));"),
    ("ng_ofdm_tx", "Tonplatz nicht vorausgelesen (um einen Platz versetzt)",
     "wire [5:0]   tk_nx    = in_fill ? {~fi_n1[5], fi_n1[4:0]} : 6'd32;",
     "wire [5:0]   tk_nx    = in_fill ? fill_k : 6'd32;"),
    ("ng_tx_ctl", "q* = größtes statt kleinstes q",
     "wire [1:0] b_qs    = b_s[0] ? 2'd0 : (b_s[1] ? 2'd1 : (b_s[2] ? 2'd2 : 2'd3));",
     "wire [1:0] b_qs    = b_s[3] ? 2'd3 : (b_s[2] ? 2'd2 : (b_s[1] ? 2'd1 : 2'd0));"),
    ("ng_tx_ctl", "e23 sperrt T1 nicht",
     "(e_slot[0] ? (p_qeb && t_s2) : (!te23_r && ((p_qf && t_s1) || p_sp)));",
     "(e_slot[0] ? (p_qeb && t_s2) : ((p_qf && t_s1) || p_sp));"),
    ("ng_tx_ctl", "q_ok ohne Vergleich des Unterrahmens", "{3{q_ok_stb && (q_ok_sf == tsfm_r)}};", "{3{q_ok_stb}};"),
    ("ng_tx_ctl", "D3 rückt nicht in den Bericht des Folgeunterrahmens", "tz3_r  <= tz3n_r;", "tz3_r  <= 1'b0;"),
    ("ng_tx_ctl", "ue_t2_akt am Latch-Punkt nicht gelöscht", "            else if (t_l63)", "            else if (1'b0)"),
    ("ng_tx_ctl", "PTT für T2 auch ohne Zuteilung",
     "(e_slot[0] ? (p_qeb && t_s2) : (!te23_r && ((p_qf && t_s1) || p_sp)));",
     "(e_slot[0] ? p_qeb : (!te23_r && ((p_qf && t_s1) || p_sp)));"),
    ("ng_tx_ctl", "sr_t1 übergangen (SR in T1 auch bei E/B)",
     "wire       p_sp    = ue_ton[0] && p_srg && (e_slot[0] ? (p_qeb && t_s2) : (p_qf || ue_ton[1]));",
     "wire       p_sp    = ue_ton[0] && p_srg && (e_slot[0] ? (p_qeb && t_s2) : 1'b1);"),
    ("ng_tx_ctl", "ue_sr_done fehlt", "            if (t_b && tp_r && tsp_r)", "            if (1'b0)"),
    ("ng_tx_ctl", "cnt_ton_tx ein Puls zu wenig", "tcnt_r <= b_n;", "tcnt_r <= b_n - 4'd1;"),
    ("ng_tx_ctl", "ue_ton_st von T1 nicht gesetzt", "ue_ton_st[13:9] <= {b_sr, b_ton[3:0]};", "ue_ton_st[13:9] <= 5'd0;"),
    ("ng_tx_ctl", "Tonsymbol ohne PTT-Vorschau",
     "wire       e_txtype  = ((e_type != T_LEER) && (e_type <= T_RA_REQ)) || e_ng || e_sw || e_ton;",
     "wire       e_txtype  = ((e_type != T_LEER) && (e_type <= T_RA_REQ)) || e_ng || e_sw;"),
    ("ng_tx_ctl", "SR-Ton ohne Bereichsprüfung 8 … 43", "wire       p_srg   = (p_srton >= 6'd8) && (p_srton <= 6'd43);",
     "wire       p_srg   = 1'b1;"),
    ("ng_tx_ctl", "Maske ohne PTT-Vorschau (tp_r)", "wire [7:0] b_ton   = !tp_r ? 8'd0 :", "wire [7:0] b_ton   = 1'b0 ? 8'd0 :"),
    ("ng_tx_top", "Töne nicht an ng_ofdm_tx", ".job_ton(oj_ton), .job_sr(oj_sr), .job_srton(oj_srton),",
     ".job_ton(8'd0), .job_sr(1'b0), .job_srton(6'd0),"),
]


# C3 (K20): Mutanten auf den Wegen von kind 7, Systemblock, Anfrage, ue_u1_akt, cnt_sb_tx; jeder Anker steht genau einmal
#     in seiner Datei; das fünfte Feld nennt die Läufe in der Reihenfolge, in der sie probiert werden. Nicht aufgenommen,
#     weil mit dem Prüfstand gleichwertig: "Blockbasis 10241" (Schreiben und Lesen verschieben sich gemeinsam), "Art 3 an
#     der BS / Art 2 am UE" (die DL-Tafeln haben kein Art 3, die UL-Tafeln kein Art 2), "RA-Burst endet nicht mit dem
#     letzten Blocksymbol" (wirkt nur auf tx_quiet, ohne Epochenwechsel unsichtbar), "Referenz der Anfrage latcht den
#     Deskriptor von Schlitz 0" (ändert nur lat_* ohne Wirkung auf den Strom).
_SB, _RA, _S0 = ("sb_a", "sb_rand"), ("ra_a",), ("sb_sw0",)
MUTANTEN_C3 = [
    ("ng_tx_coder", "Leser des ersten Blocksymbols ein Bit versetzt (10241)", "nr_addr_r <= BLK_BASIS;",
     "nr_addr_r <= BLK_BASIS + 14'd1;", _SB),
    ("ng_tx_coder", "Block-Ring ohne Umlauf (j statt j mod L)", "(bk_i_r == (bk_l_r - 8'd1)) ? 8'd0 : (bk_i_r + 8'd1)",
     "(bk_i_r + 8'd1)", _SB),
    ("ng_tx_coder", "Bitfolge im Ringbyte des Blocks gespiegelt", "wire        bk_bit   = txm_byte[bk_i_r[2:0]];",
     "wire        bk_bit   = txm_byte[3'd7 - bk_i_r[2:0]];", _SB),
    ("ng_tx_coder", "Ringlänge der Anfrage aus SW_TAB.sb_l (Schlitz nicht unterschieden)",
     "wire [7:0]  bk_l_c   = job_slot[0] ? {1'b0, src_rach[6:0]} : src_sw[27:20];",
     "wire [7:0]  bk_l_c   = src_sw[27:20];", _RA),
    ("ng_tx_coder", "Anfrage mit E = 720 Sendebit", "bk_jl_r  <= job_slot[0] ? 10'd319 : 10'd719;",
     "bk_jl_r  <= 10'd719;", _RA),
    ("ng_tx_coder", "erstes Blocksymbol ohne eigene Leser-Basis", "if (ns_blk && ns_first) begin", "if (1'b0) begin", _SB),
    ("ng_tx_coder", "TXMEM-Byte des Blocks fest 448", "idx_r   <= {4'b1110, bk_i_n[7:3]};", "idx_r   <= 9'd448;", _SB),
    ("ng_tx_coder", "Systemblock liest den Ring aus Schlitz 3", "slot_r   <= job_slot;", "slot_r   <= 2'd3;", _SB),
    ("ng_tx_ctl", "sw_en wirkt nicht auf Art 1/2 (BS)", "cf_bs_r  <= sw_en && !role_tx;", "cf_bs_r  <= !role_tx;", _S0),
    ("ng_tx_ctl", "Systemblock ohne sb_valid aktiv", "sd_sb_r[c_par]  <= !role_tx && en_r[c_par] && c_sbv;",
     "sd_sb_r[c_par]  <= !role_tx && en_r[c_par];", _SB),
    ("ng_tx_ctl", "Auftrag kind 7 auch mit sb_l = 0",
     "cq_push = role_tx ? sd_ra_r[c_par] : (en_r[c_par] && c_sbv && c_sbl);",
     "cq_push = role_tx ? sd_ra_r[c_par] : (en_r[c_par] && c_sbv);", _SB),
    ("ng_tx_ctl", "Anfrage mit Zellen auch bei L = 0",
     "sd_blk_r[c_par] <= role_tx ? (sd_ra_r[c_par] && c_ral) : (en_r[c_par] && c_sbv && c_sbl);",
     "sd_blk_r[c_par] <= role_tx ? sd_ra_r[c_par] : (en_r[c_par] && c_sbv && c_sbl);", _RA),
    ("ng_tx_ctl", "Blocksymbole nicht als NG-Symbole (e_ng)", "((e_type == T_NG_REF) || (e_type == T_NG_DATA)) && !e_sw;",
     "((e_type == T_NG_REF) || (e_type == T_NG_DATA)) && !e_sw && !e_blk;", _SB + _RA),
    ("ng_tx_ctl", "ue_ra_done nicht mit dem Auftrag der Anfrage",
     "if ((cq_h_kind == K_RACH) || ((cq_h_kind == K_BLOCK) && cq_h_slot[0]))", "if (cq_h_kind == K_RACH)", _RA),
    ("ng_tx_ctl", "cnt_sb_tx fehlt", "                if (ord_sb_r)", "                if (1'b0)", _SB),
    ("ng_tx_ctl", "ue_u1_akt aus Schlitz 2", "assign ue_u1_akt = role_tx && (sd_data_r[1] || sd_data_r[5]);",
     "assign ue_u1_akt = role_tx && (sd_data_r[2] || sd_data_r[6]);", _RA),
    ("ng_tx_ctl", "Blocksymbole mit der Stufe des Deskriptors", "mj_stufe    <= (e_ng && !e_blk) ? e_stufe : 4'd0;",
     "mj_stufe    <= e_ng ? e_stufe : 4'd0;", _SB),
    ("ng_tx_ctl", "inaktiver Systemblock sendet Referenz und Piloten",
     "wire       e_sendo   = e_send && !(!role_tx && e_blk && !sd_sb_r[e_par]);", "wire       e_sendo   = e_send;", _SB),
    ("ng_tx_ctl", "Bereich der Anfrage ohne Zellen nach dem letzten Blocksymbol nicht frei",
     "ord_last_r  <= (e_cells || e_sw || e_blk) && e_coded && e_last;",
     "ord_last_r  <= (e_cells || e_sw) && e_coded && e_last;", _RA),
    ("ng_tx_ctl", "alter RA-Auftrag kind 5 wieder am lt-Punkt von S0A (blockiert den Bereich)",
     "        if (lt_dec && role_tx && c_first && c_type == T_RA_REQ) begin\n            cq_push = sd_ra_r[c_par];",
     "        if (lt_dec && role_tx && c_type == T_S0A) begin\n            cq_push = c_ue_ok && send_ra;", _RA),
    ("ng_ofdm_tx", "Pilotzeile der Blocksymbole aus dem slot-Feld (Art != 0 wie Art 1)",
     "wire         j_art    = (job_ent[1:0] == 2'd1);", "wire         j_art    = (job_ent[1:0] != 2'd0);", _SB + _RA),
    ("ng_tx_top", "ns_blk nicht an ng_tx_coder", ".ns_blk(mj_kind == K_BLOCK),", ".ns_blk(1'b0),", _SB + _RA),
]


def lies_hex(pfad):
    """C2: ROM-Datei wie $readmemh (//-Kommentare, eine Hexzahl je Zeile) -> Liste, None wenn sie fehlt"""
    try:
        w = []
        for z in open(pfad):
            z = z.split("//")[0].strip()
            if z:
                w.append(int(z, 16))
        return w
    except (OSError, ValueError):
        return None


def ton_tafel():
    """C2: Sollinhalt von schlitz_ton.hex (c2_naht.md §2.1) aus ton_fest: Wort b = FFT-Platz ([7] Träger gültig, [5:0]
    Tonnummer), Wort 64 + n = TON_AMP[n] (n = 0 … 8), Rest 0; 80 Worte"""
    w = [0] * 80
    for t in range(tf.NT):
        w[int(tf.BIN[int(tf.TON_TRAEGER[t])])] = 0x80 | t
    for n in range(tf.N_TON_MAX + 1):
        w[64 + n] = int(tf.TON_AMP[n])
    return w


def k15_tafeln():
    """C2: Symboltafel symtab_ng3 und Tontafel schlitz_ton.hex gegen Naht und ton_fest"""
    diff = [a for a in range(256) if SYMTAB3[a] != rf.SYMTAB2[a]]
    alt_ok = all(rf.SYMTAB2[t_ * 64 + q_] == a_ for (t_, q_), (a_, _) in SYMTAB3_AENDERUNG.items())
    merke("K15", "symtab_ng3 = symtab_ng2 mit genau vier Worten (UL/UL-SF0 14: 0xD0C, 30: 0xD4C; Naht §1 Nr. 2)",
          alt_ok and len(diff) == 4, "geänderte Adressen %s, alte Werte wie Naht: %s" % (
              ["0x%02x" % a for a in diff], alt_ok))
    w = lies_hex(os.path.join(RTL, "rom", "symtab_ng3.hex"))
    merke("K15", "ng/rtl/rom/symtab_ng3.hex (C2.5) = symtab_ng3", w == SYMTAB3,
          "fehlt" if w is None else "%d Worte, abweichend %d" % (len(w), sum(1 for a, b in zip(w, SYMTAB3) if a != b)
                                                                  + abs(len(w) - 256)))
    soll = ton_tafel()
    w = lies_hex(os.path.join(RTL, "rom", "schlitz_ton.hex"))
    merke("K15", "ng/rtl/rom/schlitz_ton.hex (C2.5) = ton_fest (Naht §2.1: [7] gültig, [5:0] Ton; 64 + n TON_AMP[n])",
          w == soll, "fehlt" if w is None else "%d Worte, abweichend %d; Töne 0–7 auf Plätzen %s, A_1 … A_5 = %s" % (
              len(w), sum(1 for a, b in zip(w, soll) if a != b) + abs(len(w) - 80),
              [int(tf.BIN[int(tf.TON_TRAEGER[t])]) for t in range(8)], soll[65:70]))


def k8_mutanten(laeufe, liste=None, kenn="K8", von=0, bis=None):
    md = os.path.join(B, "mut")
    os.makedirs(md, exist_ok=True)
    n_erk = 0
    liste = MUTANTEN if liste is None else liste
    alle = laeufe
    for i, ent in enumerate(liste):
        modul, name, alt, neu = ent[:4]
        if i < von or (bis is not None and i >= bis):
            continue
        # C3: fünftes Feld = Namen der Läufe in der Reihenfolge, in der sie probiert werden (sonst alle Läufe)
        laeufe = alle if len(ent) < 5 else [r for n_ in ent[4] for r in alle if r["name"] == n_]
        text = open(os.path.join(RTL, modul + ".v")).read()
        if text.count(alt) != 1:
            merke(kenn, "Mutante %d %s: %s" % (i, modul, name), False, "Fundstelle %d-mal" % text.count(alt))
            continue
        pfad = os.path.join(md, "%s_m%d.v" % (modul, i))
        with open(pfad, "w") as f:
            f.write(text.replace(alt, neu))
        exe, rc, sek = bau(os.path.join(md, "obj_dir"), os.path.join(md, "bau_m%d.log" % i), {modul: pfad})
        if not exe:
            merke(kenn, "Mutante %d %s: %s" % (i, modul, name), False, "Bau rc=%d" % rc)
            continue
        erkannt = []
        for run in laeufe:
            r = dict(run, name="m%d_%s" % (i, run["name"]), modell=run["name"])
            d, rc2, sek2 = simuliere(exe, r, timeout=900)
            ok, _, _ = vergleiche(r, d, rc2, sek2, still=True)
            shutil.rmtree(d, ignore_errors=True)
            if not ok:
                erkannt.append(run["name"])
                break
        n_erk += bool(erkannt)
        merke(kenn, "Mutante %d %s: %s" % (i, modul, name), bool(erkannt),
              ("erkannt in %s" % erkannt[0]) if erkannt else "nicht erkannt")
        shutil.rmtree(os.path.join(md, "obj_dir"), ignore_errors=True)
    return n_erk


# ---------------------------------------------------------------------------------------------------- Bericht
def bericht(zeilen, zusatz, zeile, version):
    z = ["# ng/tb/tx_top – Prüfstand NG-Sendekette ng/rtl/ng_tx_top.v (ng_tx_ctl, ng_tx_coder) im Kernaufbau gegen "
         "ng/sim/rahmen_fest.py",
         "Lauf:       %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "Aufruf:     %s" % AUFRUF,
         "Werkzeuge:  %s" % version,
         "Ergebnis:   %s" % zeile, "",
         "Läufe (Werte = verglichene Abtastwerte hinter ng_txlp; err = Pulse je err_vec-Bit; sat = Sättigungen im "
         "Sollstrom):"]
    z += ["  " + x for x in zeilen]
    z.append("")
    z += zusatz
    z.append("")
    z.append("Prüfpunkte:")
    for k, name, ok, wert in pruef:
        z.append("  %-4s %-62s %s %s" % (k, name, "OK  " if ok else "FAIL", wert))
    z.append("")
    try:
        alt = open(ERGEBNIS).read()
        if SYN_A + " (" in alt and SYN_E in alt:
            z.append(alt[alt.index(SYN_A + " ("): alt.index(SYN_E) + len(SYN_E)])
        else:
            z.append("%s (make synth)\nnoch nicht gelaufen\n%s" % (SYN_A, SYN_E))
    except OSError:
        z.append("%s (make synth)\nnoch nicht gelaufen\n%s" % (SYN_A, SYN_E))
    z.append("")
    z.append(zeile)
    with open(ERGEBNIS, "w") as f:
        f.write("\n".join(z) + "\n")


def aufraeumen():
    for wurzel, ordner, _ in os.walk(B):
        if "obj_dir" in ordner:
            shutil.rmtree(os.path.join(wurzel, "obj_dir"), ignore_errors=True)
    for wurzel, _, dateien in os.walk(B):
        for d in dateien:
            p = os.path.join(wurzel, d)
            try:
                if os.path.getsize(p) > 1 << 20 or d.endswith(".gch"):
                    os.remove(p)
            except OSError:
                pass


def werkzeug_versionen():
    try:
        v = subprocess.run(["verilator", "--version"], stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError:
        v = "verilator ?"
    return "%s, Python %s, numpy %s" % (v, sys.version.split()[0], np.__version__)


def laeufe_fahren(exe, laeufe, kenn="K4"):
    """Läufe simulieren und vergleichen; Rückgabe (Zeilen, Messwerte je Lauf)"""
    zeilen, mess = [], {}
    for run in laeufe:
        d, rc2, sek2 = simuliere(exe, run)
        ok, zl, ms = vergleiche(run, d, rc2, sek2, kenn=kenn)
        zeilen.append(zl)
        mess[run["name"]] = ms
        try:
            os.remove(os.path.join(d, "o.smp"))
        except OSError:
            pass
    return zeilen, mess


def exe_holen():
    """C1: Kompilat aus Schritt 1 weiterverwenden, sonst neu bauen (ohne eigenen Prüfpunkt; Fehler -> K0)"""
    exe = os.path.join(B, "obj_dir", "tb")
    if os.path.isfile(exe):
        return exe
    exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "verilator_bau.log"))
    if exe is None:
        merke("K0", "Verilator-Bau für diesen Schritt", False, "rc=%d" % rc)
    return exe


def speichere(teil, zeilen, zusatz):
    os.makedirs(ERG, exist_ok=True)
    with open(os.path.join(ERG, "teil%d.json" % teil), "w") as f:
        json.dump(dict(P=pruef, zeilen=zeilen, zusatz=zusatz, zeit=datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
                  f, ensure_ascii=False)


def schritt(teil, von=0, bis=None):
    """C1: ein Schritt des Prüfstands (1: Bestand, 2: Läufe sw_*, 3: Mutanten Bestand, 4/5: Mutanten C1);
    C2: 6: Tafeln und Läufe ton_*, 7/8: Mutanten C2; C3: 9: Vektoren, Tafel, Läufe sb_*, 10: Läufe ra_*,
    11/12/13: Mutanten C3"""
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(LAUF, exist_ok=True)
    zeilen, zusatz = [], []
    try:
        if teil == 1:
            k1_lint()
            k2_modell()
            exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "verilator_bau.log"))
            merke("K3", "Verilator-Bau tb_tx_top", exe is not None, "rc=%d, %.0f s" % (rc, sek))
            if exe:
                zeilen, mess = laeufe_fahren(exe, szenarien())
                zusatz += auswertung(mess)
                if "ue" in mess and mess["ue"].get("u2"):
                    u2 = mess["ue"]["u2"]
                    dl = sorted(set(x["dl"] for x in u2["steig"]))
                    zusatz.append("ue_u2_akt (Lauf ue, symtab_ng1, Vorlauf %d; nur gemessen, kein Prüfpunkt): %d Sendungen U2, "
                                  "Anstieg bei DL 0 + %s, Abstand zum frühesten SREF-Ereignis %s, Abfall bei DL 0 + %s, "
                                  "Flanken = Sendeentscheidung: %s" % (
                                      u2["vorlauf"], u2["n"], dl, sorted(set(SREF_FRUEH - d for d in dl)),
                                      sorted(set(u2["fall"])), u2["ok"]))
        elif teil == 2:
            exe = exe_holen()
            if exe:
                zeilen, mess = laeufe_fahren(exe, szenarien_sw(), kenn="K9")
                zusatz += auswertung_sw(mess)
        elif teil == 3:
            exe = exe_holen()
            kurz = [r for r in szenarien() if r["name"] in ("dl_voll", "dl_leer", "fehler", "dl_w0l0", "dl_w1l0",
                                                             "dl_w0l1", "ue", "frist_ll1")]
            k8_mutanten(kurz)
        elif teil in (4, 5):
            kurz = [r for r in szenarien_sw() if r["name"] in ("sw_rand", "sw_a", "sw_ll1")]
            kurz.sort(key=lambda r: ("sw_rand", "sw_a", "sw_ll1").index(r["name"]))
            k8_mutanten(kurz, MUTANTEN_C1, "K12", von, bis)
        elif teil == 6:                                              # C2: Tafeln, Läufe ton_*
            k15_tafeln()
            exe = exe_holen()
            if exe:
                zeilen, mess = laeufe_fahren(exe, szenarien_ton(), kenn="K13")
                zusatz += auswertung_ton(mess)
        elif teil in (7, 8):                                         # C2: Mutanten K16 (Schritte 7, 8)
            kurz = [r for r in szenarien_ton() if r["name"] in ("ton_e", "ton_b", "ton_f")]
            kurz.sort(key=lambda r: ("ton_e", "ton_b", "ton_f").index(r["name"]))
            k8_mutanten(kurz, MUTANTEN_C2, "K16", von, bis)
        elif teil == 9:                                              # C3: Vektoren, Tafel, Läufe sb_* (BS)
            k18_vektoren()
            zusatz += k19_tafel()
            exe = exe_holen()
            if exe:
                zeilen, mess = laeufe_fahren(exe, [r for r in szenarien_c3() if r["sz"]["rolle"] == "bs"], kenn="K17")
                zusatz += auswertung_c3(mess)
        elif teil == 10:                                             # C3: Läufe ra_* (UE)
            exe = exe_holen()
            if exe:
                zeilen, mess = laeufe_fahren(exe, [r for r in szenarien_c3() if r["sz"]["rolle"] == "ue"], kenn="K17")
                zusatz += auswertung_c3(mess)
        else:                                                        # C3: Mutanten K20 (Schritte 11–13)
            kurz = [r for r in szenarien_c3() if r["name"] in ("sb_a", "sb_rand", "ra_a", "sb_sw0")]
            k8_mutanten(kurz, MUTANTEN_C3, "K20", von, bis)
    except Exception as e:                                           # noqa: BLE001
        import traceback
        traceback.print_exc()
        merke("K0", "Ablauf Schritt %d" % teil, False, "Ausnahme: %r" % e)
    finally:
        for wurzel, _, dateien in os.walk(LAUF):                     # Stromdateien > 1 MB sofort löschen
            for d in dateien:
                p = os.path.join(wurzel, d)
                try:
                    if os.path.getsize(p) > 1 << 20:
                        os.remove(p)
                except OSError:
                    pass
        shutil.rmtree(os.path.join(B, "mut", "obj_dir"), ignore_errors=True)
    speichere(teil, zeilen, zusatz)
    nf = sum(1 for p in pruef if not p[2])
    print("SCHRITT %d %s checks=%d failed=%d" % (teil, "PASS" if nf == 0 else "FAIL", len(pruef), nf), flush=True)
    return nf == 0


def c2_vergleich_zeilen():
    """C3.12: Ergebnis von vergleich_c2.py (build/erg/c2_vergleich.json) als Textzeilen; veraltet, wenn sich eine der
    Sender-Quellen seit der Messung geändert hat"""
    p = os.path.join(ERG, "c2_vergleich.json")
    if not os.path.isfile(p):
        return []
    j = json.load(open(p))
    import hashlib
    jetzt = {q: hashlib.sha256(open(os.path.join(RTL, q), "rb").read()).hexdigest()[:16] for q in j["sha"]}
    kopf = ("Vergleich mit dem RTL des Stands C2 (vergleich_c2.py, kein Prüfpunkt): dieselben Läufe der Schritte 1, 2, 6 "
            "mit ng/stand/c2_rtl (Prüfstand C2) und mit dem lebenden RTL; o.log Zeile für Zeile samt Takt (ohne WB/U1/SB), "
            "o.smp, o.sum (ohne N_SB_TX); Differenzzeilen: C = Annahme eines Coder-Auftrags (kind, Stufe, rv, Parität, "
            "Schlitz, Takt), D = done (Takt, err, done_len, Dauer, Schreibzugriffe, erste/letzte Adresse, Vortakt):")
    if jetzt != j["sha"]:
        return [kopf, "  VERALTET – Sender-Quellen seit der Messung geändert: %s" % sorted(
            q for q in jetzt if jetzt[q] != j["sha"][q]), ""]
    return [kopf] + ["  " + z for z in j["zeilen"]] + [""]


def abschluss():
    """C1: ergebnis.txt aus build/erg/teil1 … teil5.json (C2: … teil8.json); Baureste löschen"""
    global pruef
    pruef = []
    zeilen, zusatz = [], []
    fehlt = []
    for t in SCHRITTE:
        p = os.path.join(ERG, "teil%d.json" % t)
        if not os.path.isfile(p):
            fehlt.append(t)
            continue
        j = json.load(open(p))
        pruef += [tuple(x) for x in j["P"]]
        zeilen += j["zeilen"]
        if j["zusatz"]:
            zusatz += j["zusatz"] + [""]
    for t in fehlt:
        pruef.append(("K0", "Schritt %d gelaufen" % t, False, "build/erg/teil%d.json fehlt" % t))
    zusatz += c2_vergleich_zeilen()                                  # C3.12: RTL Stand C2 gegen Stand C3 (kein Prüfpunkt)
    aufraeumen()
    n = len(pruef)
    nf = sum(1 for p in pruef if not p[2])
    n_alt = sum(1 for p in pruef if p[0] in ("K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8"))
    nf_alt = sum(1 for p in pruef if p[0] in ("K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8") and not p[2])
    c2 = ("K13", "K14", "K15", "K16")                                # C2
    n_c2 = sum(1 for p in pruef if p[0] in c2)
    nf_c2 = sum(1 for p in pruef if p[0] in c2 and not p[2])
    c3 = ("K17", "K18", "K19", "K20")                                # C3
    n_c3 = sum(1 for p in pruef if p[0] in c3)
    nf_c3 = sum(1 for p in pruef if p[0] in c3 and not p[2])
    zusatz.append("Bestand (K1–K8, symtab_ng1, sw_en = 0): %d Prüfpunkte, %d fehlgeschlagen; neu C1 (K9–K12): %d, %d "
                  "fehlgeschlagen; neu C2 (K13–K16, Töne): %d, %d fehlgeschlagen; neu C3 (K17–K20, Systemblock, "
                  "Anfrage): %d, %d fehlgeschlagen; übrige (K0) %d, %d fehlgeschlagen." % (
                      n_alt, nf_alt,
                      sum(1 for p in pruef if p[0] in ("K9", "K10", "K11", "K12")),
                      sum(1 for p in pruef if p[0] in ("K9", "K10", "K11", "K12") and not p[2]), n_c2, nf_c2,
                      n_c3, nf_c3,
                      sum(1 for p in pruef if p[0] == "K0"), sum(1 for p in pruef if p[0] == "K0" and not p[2])))
    try:                                                             # C2.14: Alter des übernommenen Synthese-Abschnitts
        alt_ = open(ERGEBNIS).read()
        m_ = re.search(r"%s \(make synth, (\d{4}-\d\d-\d\d)" % SYN_A, alt_)
        if m_ and m_.group(1) < "2026-11-28":
            zusatz.append("Hinweis: Der Abschnitt „Synthese“ unten stammt vom %s, also vom RTL vor C1, C2 und C3 (Stand M2, "
                          "Bericht C1.9) ohne Steuerbereich, Tonsymbole, Systemblock und Anfrage; mit dem RTL von C2 und C3 "
                          "ist make synth nicht gelaufen." % m_.group(1))
    except OSError:
        pass
    zeile = "NG_TB_RESULT tx_top %s checks=%d failed=%d" % ("PASS" if nf == 0 else "FAIL", n, nf)
    bericht(zeilen, zusatz, zeile, werkzeug_versionen())
    print(zeile, flush=True)
    return nf == 0


def alles(nur=None, mutanten=True):
    """ohne Schritte: alle nacheinander (über 600 s) bzw. --nur NAME[,NAME] (Bestand oder sw_*, ohne Lint, Mutanten)"""
    if nur:
        os.makedirs(LOG, exist_ok=True)
        os.makedirs(LAUF, exist_ok=True)
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "verilator_bau.log"))
        merke("K3", "Verilator-Bau tb_tx_top", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        if exe:
            alt = [r for r in szenarien() if r["name"] in nur]
            neu = [r for r in szenarien_sw() if r["name"] in nur]
            ton = [r for r in szenarien_ton() if r["name"] in nur]                  # C2
            c3l = [r for r in szenarien_c3() if r["name"] in nur]                   # C3
            _, mess = laeufe_fahren(exe, alt)
            if alt:
                for z_ in auswertung(mess):
                    print(z_)
            _, mess = laeufe_fahren(exe, neu, kenn="K9")
            if neu:
                for z_ in auswertung_sw(mess):
                    print(z_)
            _, mess = laeufe_fahren(exe, ton, kenn="K13")
            if ton:
                for z_ in auswertung_ton(mess):
                    print(z_)
            _, mess = laeufe_fahren(exe, c3l, kenn="K17")                          # C3
            if c3l:
                for z_ in auswertung_c3(mess):
                    print(z_)
        nf = sum(1 for p in pruef if not p[2])
        print("NG_TB_RESULT tx_top %s checks=%d failed=%d" % ("PASS" if nf == 0 else "FAIL", len(pruef), nf), flush=True)
        return nf == 0
    ok = True
    for t in SCHRITTE if mutanten else (1, 2, 6, 9, 10):
        pruef.clear()
        ok &= schritt(t, *TEIL_MUT.get(t, (0, None)))
    return abschluss() and ok


TEIL_MUT = {4: (0, 8), 5: (8, None), 7: (0, 9), 8: (9, None),   # C1: Mutanten K12, C2: K16 in je zwei Schritten
            11: (0, 7), 12: (7, 15), 13: (15, None)}           # C3: K20 in drei Schritten
SCHRITTE = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)        # C2: Schritte 6-8 neu; C3: 9-13 neu


def auswertung(mess):
    """K5, K6, K7 aus den Läufen; Rückgabe Textzeilen für ergebnis.txt"""
    z = []
    if "frist_128" in mess:
        ms = mess["frist_128"]
        r14 = [x for x in ms["res"] if x[0] == 14]
        e2 = ms["s"].get("N_ERRVEC2", -1)
        rmin = min(x[1] for x in r14) if r14 else -1
        tmax = max(x[2] for x in r14) if r14 else -1
        n14 = sum(1 for x in ms["m"]["schlitze"] if x["stufe"] == 14)
        merke("K5", "Frist 128 Takte: Stufe 14 in %d Schlitzen, kein err_vec[2]" % n14,
              e2 == 0 and len(r14) == n14 == 11 and rmin > 0,
              "err_vec[2]=%d, Schlitze=%d, Coder je Auftrag max %d Takte, Reserve min %d Takte" % (e2, len(r14), tmax, rmin))
        z.append("Frist (Lauf frist_128, 128 Takte je Abtastwert, LATCH_LEAD 2, BS): Coder-Auftrag Stufe 14 von der Annahme bis")
        z.append("  done höchstens %d Takte; Reserve von done bis zum tx_sym_start des NG_REF (dort wird das erste" % tmax)
        z.append("  Datensymbol ausgewertet) mindestens %d Takte; Frist ab lt = 2 · 68 · 128 = 17 408 Takte." % rmin)
        for n_, ms2 in mess.items():
            if ms2["res"]:
                je = {}
                for st, rr, tt in ms2["res"]:
                    je.setdefault(st, []).append((rr, tt))
                z.append("  %-10s Reserve min / Coder max je Stufe: %s" % (n_, ", ".join(
                    "%d: %d/%d" % (st, min(a for a, _ in v), max(b for _, b in v)) for st, v in sorted(je.items()))))
    if "frist_ll1" in mess:
        ms = mess["frist_ll1"]
        e2 = ms["s"].get("N_ERRVEC2", -1)
        merke("K5", "Gegenprobe LATCH_LEAD = 1: err_vec[2] wie vorhergesagt (> 0)", e2 > 0 and e2 == ms["m"]["fehler"][2],
              "err_vec[2]=%d, Modell %d, verspätete Schlitze %d" % (e2, ms["m"]["fehler"][2],
                                                                    sum(1 for x in ms["m"]["schlitze"] if not x["rechtzeitig"])))
    if "dl_w0l0" in mess:
        ms = mess["dl_w0l0"]
        m = ms["m"]
        per = m["perioden"]
        alt = np.repeat(np.array([p["typ"] not in (11, 12) for p in per]), rf.SYM)
        gleich = np.array_equal(m["aus_i"][alt], m["alt_i"][alt]) and np.array_equal(m["aus_q"][alt], m["alt_q"][alt])
        k4ok = all(x[2] for x in pruef if x[1].startswith("dl_w0l0: Abtaststrom"))
        merke("K6", "win_en = txlp_en = 0: alte Symbole = tx.py (Bestand)", gleich and k4ok,
              "%d Werte alter Symbole, Strom RTL = Modell: %s" % (int(alt.sum()), k4ok))
    if "dl_390" in mess and "dl_390_128" in mess:
        a = mess["dl_390"]
        b = mess["dl_390_128"]
        ok = all(x[2] for x in pruef if x[1].startswith("dl_390"))
        merke("K7", "390/391 und 128 Takte: derselbe Strom (beide = Modell)", ok and a["n"] == b["n"],
              "%d / %d Werte, Takte %d / %d" % (a["n"], b["n"], a["s"].get("CYCLES", -1), b["s"].get("CYCLES", -1)))
    if "ue" in mess:
        # Nachlauf: letzter Abtastwert != 0 hinter G33 nach dem Ende eines Sendeabschnitts (S-Symbole, hnap_ptt)
        m = mess["ue"]["m"]
        per = m["perioden"]
        an = np.array([1 if (p["send"] and (0 < p["typ"] <= 9 or p["typ"] in (11, 12))) else 0 for p in per])
        S = an | (np.concatenate([[0], an[:-1]]) & np.concatenate([an[1:], [0]]))
        nz = (m["aus_i"] != 0) | (m["aus_q"] != 0)
        nach, vorl = [], []
        for p in range(len(S)):
            if S[p] and (p + 1 == len(S) or not S[p + 1]):
                e = p * rf.SYM + rf.SYM - 1
                w = np.nonzero(nz[e + 1: e + 61])[0]
                nach.append(int(w[-1]) + 1 if len(w) else 0)
            if S[p] and (p == 0 or not S[p - 1]):
                a = p * rf.SYM
                w = np.nonzero(nz[max(0, a - 68): a])[0]
                vorl.append(68 - int(w[0]) if len(w) else 0)
        merke("K4", "ue: Nachlauf hinter G33 <= PTT.tail 34, kein Wert != 0 vor dem Abschnitt",
              max(nach) <= 34 and max(vorl) == 0, "Abschnitte %d, größter Nachlauf %d Abtastwerte, Vorlauf-Werte %d"
              % (len(nach), max(nach), max(vorl)))
        z.append("UE (Lauf ue): %d Sendeabschnitte; letzter Abtastwert != 0 hinter G33 höchstens %d Abtastwerte nach dem Ende"
                 % (len(nach), max(nach)))
        z.append("  des letzten Symbols (PTT.tail 34 nötig: 1 Auslauf W1 + 32 Nachlauf G33 + 1 Vorausrechnung).")
    # Abdeckung: Stufen, Bänke, Paritäten, rv der Schlitze mit Zellen; leere Schlitze (REF + NG-Piloten ohne Zellen)
    st_bs, st_ue, bank, par, rvs, leer_bs = set(), set(), set(), set(), set(), 0
    for n_, ms in mess.items():
        m = ms["m"]
        bs_ = mess[n_]["rolle"] == "bs"
        for x in m["schlitze"]:
            if x["rechtzeitig"]:
                (st_bs if bs_ else st_ue).add(x["stufe"])
                bank.add(x["slot"] & 1)
                par.add(x["k"] % 2)
                rvs.add(x["rv"])
        if bs_:
            refs = sum(1 for p in m["perioden"] if p["typ"] == 11 and p["send"])
            leer_bs += refs - sum(1 for x in m["schlitze"] if x["rechtzeitig"])
    merke("K4", "Abdeckung: alle 15 Stufen (BS), Bänke 0/1, Paritäten 0/1, rv 0-3, leere Schlitze",
          len(st_bs) == 15 and bank == {0, 1} and par == {0, 1} and rvs == {0, 1, 2, 3} and leer_bs > 0,
          "Stufen BS %d, UE %d, Bänke %s, Paritäten %s, rv %s, leere/ohne Zellen gesendete BS-Schlitze %d"
          % (len(st_bs), len(st_ue), sorted(bank), sorted(par), sorted(rvs), leer_bs))
    sat = [(n_, int(ms["m"]["aus_sat"].sum()), int(ms["m"]["vor_sat"].sum())) for n_, ms in mess.items()]
    z.append("Sättigungen im Sollstrom je Lauf (hinter G33 / vor G33): " + ", ".join("%s %d/%d" % x for x in sat))
    # Sättigungen nach Nutzlastart, überlagerte Abtastwerte (alter Abtastwert 0 + Auslauf W1), Summenüberlauf
    n_null = s_null_v = s_null_a = s_sonst_v = s_sonst_a = n_ueb = n_ov = 0
    for n_, ms in mess.items():
        m = ms["m"]
        nul = sum(1 for x in m["schlitze"] if not np.any(x["bits"]))
        if nul:
            n_null += nul
            s_null_v += int(m["vor_sat"].sum())
            s_null_a += int(m["aus_sat"].sum())
        else:
            s_sonst_v += int(m["vor_sat"].sum())
            s_sonst_a += int(m["aus_sat"].sum())
        si, sq = m["alt_i"] + m["ng_i"], m["alt_q"] + m["ng_q"]
        n_ueb += int(np.sum(((m["alt_i"] != 0) | (m["alt_q"] != 0)) & ((m["ng_i"] != 0) | (m["ng_q"] != 0))))
        n_ov += int(np.sum((si > 32767) | (si < -32768) | (sq > 32767) | (sq < -32768)))
    z.append("Sättigungen nach Nutzlast (Summe über alle Läufe, Schlitz-Sendungen mehrfach gezählt): Läufe mit Nullnutzlast")
    z.append("  (%d Schlitze Nullnutzlast, QPSK 1/5) %d vor / %d hinter G33; Läufe nur mit Zufalls-/Musternutzlast (%d Schlitze)"
             % (n_null, s_null_v, s_null_a, sum(len(ms["m"]["schlitze"]) for ms in mess.values()
                                                if not any(not np.any(x["bits"]) for x in ms["m"]["schlitze"]))))
    z.append("  %d vor / %d hinter G33; NG-Schlitze in allen Läufen %d; überlagerte Abtastwerte (alt und NG != 0) %d, davon"
             % (s_sonst_v, s_sonst_a, sum(len(ms["m"]["schlitze"]) for ms in mess.values()), n_ueb))
    z.append("  mit Überlauf der Summe %d." % n_ov)
    return z


def auswertung_sw(mess):
    """C1: Abdeckung und Messwerte der Läufe sw_* (K10, K9 Raster); Rückgabe Textzeilen für ergebnis.txt"""
    z = []
    R = {r["name"]: r for r in szenarien_sw()}
    # Abdeckung über alle BS-Läufe mit sw_en = 1
    kand_ok, kand_ung, Ls, n_ein, ueber, par, stufen_d, ohne_commit, ohne_valid = set(), set(), set(), set(), 0, set(), \
        set(), 0, 0
    for n_, ms in mess.items():
        if n_ not in R or ms["rolle"] != "bs" or "sw" not in ms or not R[n_]["sz"].get("sw_en"):
            continue
        sz = R[n_]["sz"]
        for x in ms["m"]["steuer"]:
            par.add(x["k"] % 2)
            ok_e = [e for e in x["eintraege"] if e[2]]
            n_ein.add(len(ok_e))
            for _, kand, ok in x["eintraege"]:
                (kand_ok if ok else kand_ung).add(kand)
            cov = [rf.KAND_SE[kand][0] + t for _, kand, ok in ok_e for t in range(rf.KAND_SE[kand][1])]
            ueber += len(cov) != len(set(cov))
            if ok_e:
                Ls.add(int(sz["teil"][x["k"]].get("ring_l", 72)) & 0x7F)
        for k, tr in sz["teil"].items():
            if not tr.get("commit", True):
                ohne_commit += 1
            elif not any(x is not None for x in (tr.get("sw") or [])):
                ohne_valid += 1
        for x in ms["m"]["schlitze"]:
            if x["rechtzeitig"]:
                stufen_d.add((x["slot"], x["stufe"]))
    lmax = max([(r["kend"] - r["sz"]["k_start"]) for n_, r in R.items() if r["sz"]["rolle"] == "bs" and n_ in mess],
               default=0)
    ok = (kand_ok >= {0, 1, 2, 3, 4} and kand_ung >= {5, 6, 7} and Ls >= {72, 1, 71, 127} and n_ein >= {0, 1, 2, 3}
          and ueber >= 3 and par == {0, 1} and ohne_commit > 0 and ohne_valid > 0 and lmax >= 16 and
          all((s_, st) in stufen_d for s_ in range(4) for st in (0, 14)))
    merke("K10", "Abdeckung: kand 0–4 ausgewertet, 5–7 übergangen, L 72/1/71/127, 0–3 Einträge, Überdeckung, "
          "Paritäten, ohne COMMIT/Eintrag, D0–D3 in Stufe 0 und 14, >= 16 Unterrahmen", ok,
          "kand %s / übergangen %s, L %s, Einträge je Auftrag %s, Überdeckungen %d, Paritäten %s, ohne COMMIT %d, "
          "ohne gültigen Eintrag %d, Schlitz/Stufe %s, längster Lauf %d Unterrahmen" % (
              sorted(kand_ok), sorted(kand_ung), sorted(Ls), sorted(n_ein), ueber, sorted(par), ohne_commit, ohne_valid,
              sorted(stufen_d), lmax))
    if "sw_390" in mess and "sw_390_128" in mess:
        a, b = mess["sw_390"], mess["sw_390_128"]
        ok = all(x[2] for x in pruef if x[1].startswith("sw_390"))
        merke("K9", "sw_390: 390/391 und 128 Takte liefern denselben Strom (beide = Modell)", ok and a["n"] == b["n"],
              "%d / %d Werte, Takte %d / %d" % (a["n"], b["n"], a["s"].get("CYCLES", -1), b["s"].get("CYCLES", -1)))
    # Messwerte kind 6
    z.append("Coder-Auftrag kind 6 (Steuerworte), gemessen in Takten: Dauer = Annahme bis done; lt -> Annahme = vom")
    z.append("  lt-Ereignis von DL 0 (tb_stb) bis zur Annahme im Coder; Reserve = von done bis zum tx_sym_start von DL 63")
    z.append("  davor (dort wird SE0 ausgewertet; negativ = zu spät) bzw. bis zum Sendebeginn von SE0 (tx_sym_start DL 0):")
    je = {}
    for n_, ms in mess.items():
        for j in ms.get("sw", {}).get("jobs", []):
            key = (j["raster"], j["L"], tuple(j["kands"]))
            je.setdefault(key, []).append((n_, j))
    for ((ra, ll), L, kands), v in sorted(je.items()):
        t = sorted(set(j["takte"] for _, j in v))
        re_ = [j["res_eval"] for n_, j in v if j["res_eval"] is not None]
        rs_ = [j["res_send"] for n_, j in v if j["res_send"] is not None]
        al = [j["ab_lt"] for _, j in v if j["ab_lt"] is not None]
        z.append("  Raster %d LL %d L %3d kand %-8s Dauer %-7s Bits %3d  lt -> Annahme %s  Reserve Auswertung min %s, "
                 "Sendebeginn min %s  (%s, %d Aufträge)" % (
                     ra, ll, L, ",".join(str(c) for c in kands) or "-", t, v[0][1]["bits"], sorted(set(al)),
                     min(re_) if re_ else "-", min(rs_) if rs_ else "-", ", ".join(sorted(set(n_ for n_, _ in v))), len(v)))
    for n_, ms in mess.items():
        u2 = ms.get("u2")
        if u2:
            dl = sorted(set(x["dl"] for x in u2["steig"]))
            z.append("ue_u2_akt (Lauf %s, Vorlauf %d Abtastwerte): %d Sendungen U2; Anstieg bei DL 0 + %s Abtastwerten, "
                     "Abstand zum frühesten SREF-Ereignis (DL 0 + 135) %s; Abfall bei DL 0 + %s; Flanken = Sendeentscheidung: %s"
                     % (n_, u2["vorlauf"], u2["n"], dl, sorted(set(SREF_FRUEH - d for d in dl)),
                        sorted(set(u2["fall"])), u2["ok"]))
    return z


# C2: Zeilen der Regel c2_naht.md §2.3, die die Läufe ton_* zusammen abdecken müssen (K14)
TON_ZEILEN = ("T1 F 2q*", "T1 F 2q*+1", "T1 F nur SR", "T1 F PTT ohne Ton", "T1 durch e23 gesperrt (F)",
              "T1 durch e23 gesperrt (E/B/aus)", "T1 E SR", "T1 B SR", "T1 aus SR", "T2 E Quittungen",
              "T2 E Quittungen+SR", "T2 E PTT ohne Ton", "T2 B 2q*", "T2 B 2q*+1", "T2 B nur SR", "T2 B PTT ohne Ton",
              "T2 F/aus nie")
TON_Q = ("q_ok ohne Merker", "q_ok falscher Unterrahmen", "q_ok gezählt", "q_ok D3 gezählt")


def auswertung_ton(mess):
    """C2: Abdeckung der Regel (K14), 390/391 gegen 128, Gegenproben ton_en = 0 / sw_en = 0; Textzeilen"""
    z = []
    R = {r["name"]: r for r in szenarien_ton()}
    lab, ql, qs, ns, d3 = set(), set(), set(), set(), 0
    for n_, ms in mess.items():
        t = ms.get("ton")
        if not t or not t["aktiv"]:
            continue
        lab |= set(t["label"])
        ql |= set(t["q_label"])
        qs |= set(q for _, q in t["qs"])
        ns |= set(t["n"])
        d3 += t["d3"]
    fehlt = [x for x in TON_ZEILEN if x not in lab] + [x for x in TON_Q if x not in ql]
    ok = not fehlt and qs >= {0, 1, 2, 3} and ns >= {1, 2, 3, 4, 5} and d3 > 0
    merke("K14", "Abdeckung: jede Zeile der Regel §2.3, q* = 0 … 3, n = 1 … 5 Töne, q_ok-Fälle, D3 im Folgeunterrahmen",
          ok, "Zeilen %d/%d, q_ok-Fälle %d/%d, q* %s, n %s, T2 mit D3 %d%s" % (
              len(TON_ZEILEN) - len([x for x in TON_ZEILEN if x not in lab]), len(TON_ZEILEN),
              len(TON_Q) - len([x for x in TON_Q if x not in ql]), len(TON_Q), sorted(qs), sorted(ns), d3,
              (", fehlt: %s" % fehlt) if fehlt else ""))
    for n390, n128 in (("ton_390", "ton_f"), ("ton_e_390", "ton_e"), ("ton_b_390", "ton_b")):   # C2.14: + E, B
        if n390 in mess and n128 in mess:
            a, b = mess[n390], mess[n128]
            ok = (all(x[2] for x in pruef if x[1].startswith(n390 + ":") or x[1].startswith(n128 + ":")) and
                  a["n"] == b["n"] and np.array_equal(a["m"]["aus_i"], b["m"]["aus_i"]) and
                  np.array_equal(a["m"]["aus_q"], b["m"]["aus_q"]) and np.array_equal(a["m"]["ptt"], b["m"]["ptt"]))
            merke("K14", "%s: 390/391 und 128 Takte liefern denselben Strom mit Tönen (beide = Modell, wie %s)" % (
                n390, n128), ok, "%d / %d Werte, Takte %d / %d" % (a["n"], b["n"], a["s"].get("CYCLES", -1),
                                                                    b["s"].get("CYCLES", -1)))
    # K15: Sollstrom der Tonsymbole (ton_strom) gegen ton_fest.sende_ton (S-T1 … S-T3) bei leeren Nachbarperioden
    n_v, abw = 0, []
    for n_, ms in mess.items():
        m, t = ms["m"], ms["m"].get("ton")
        if not t or n_ not in R:
            continue
        per = m["perioden"]
        for b in t["b"]:
            p = (b["k"] - R[n_]["k_von"]) * 64 + b["q"]
            if not b["send"] or p < 1 or p + 1 >= len(per) or any(
                    per[x]["send"] and per[x]["typ"] in (rf.T_NG_REF, rf.T_NG_DATA) for x in (p - 1, p + 1)):
                continue
            w = tf.sende_ton(b["maske"][None, :], tiefpass=False)
            a, w0 = p * rf.SYM, tf.TON_BEGINN_W1
            n_v += 1
            if not (np.array_equal(m["vor_i"][a:a + rf.SYM + 1], w["w1_i"][0, w0:w0 + rf.SYM + 1]) and
                    np.array_equal(m["vor_q"][a:a + rf.SYM + 1], w["w1_q"][0, w0:w0 + rf.SYM + 1])):
                abw.append((n_, b["k"], b["t"] + 1))
    merke("K15", "Sollstrom Tonsymbol (Fenster W1, 69 Werte) = ton_fest.sende_ton bei leeren Nachbarn", n_v > 0 and not abw,
          "%d Tonsymbole verglichen, abweichend %d%s" % (n_v, len(abw), (" z. B. %s" % (abw[0],)) if abw else ""))
    for n_ in ("ton_aus0", "ton_ohne_sw"):
        if n_ in mess:
            t = mess[n_].get("ton") or {}
            ok = (all(x[2] for x in pruef if x[1].startswith(n_ + ":")) and not t.get("aktiv", True) and
                  t.get("gesendet", 1) == 0 and t.get("p_an", 1) == 0 and not t.get("dist"))
            merke("K14", "%s: Typ 13 ist LEER (%s), Strom = Stand C1, keine Tonsignale" % (
                n_, R[n_]["sz"].get("ton_cfg") and "sw_en = 0" or "ton_en = 0"), ok,
                "Prüfpunkte des Laufs bestanden: %s, gesendete Tonsymbole %s, ue_t2_akt-Flanken %d" % (
                    all(x[2] for x in pruef if x[1].startswith(n_ + ":")), t.get("gesendet"), len(t.get("dist", []))))
    z.append("Tonsymbole (Läufe ton_*): gesendet / ue_sr_done / Töne je Symbol / Abstand ue_t2_akt -> SREF-Ereignis "
             "(DL 0 + 135) / Abfall ue_t2_akt (Lage im DL-Unterrahmen):")
    for n_, ms in mess.items():
        t = ms.get("ton")
        if not t:
            continue
        z.append("  %-12s %s: %d Tonsymbole, %d mit SR, n = %s, Abstand %s (Vorlauf %d), Abfall bei DL 0 + %s" % (
            n_, "aktiv" if t["aktiv"] else "Typ 13 LEER", t["gesendet"], t["sd"],
            sorted(set(t["n"])) or "-", sorted(set(t["dist"])) or "-", t["vorlauf"], sorted(set(t["fall"])) or "-"))
    z.append("  Regelzeilen abgedeckt: %s" % ", ".join(x for x in TON_ZEILEN if x in lab))
    # C2.14: Zeitlagen je Lauf (gemessen am RTL): PTT vor/nach dem Tonsymbol (Abtastwerte), Punkt P und Annahme des
    #        Auftrags Typ 13 vor dem Sendebeginn (Takte), unsicher gemeldete Tonsymbole von rahmen_fest
    z.append("Zeitlagen der Tonsymbole (C2.14, gemessen am RTL; Raster = Takte je Abtastwert): PTT steigt vor dem Sendebeginn / "
             "fällt nach dem Ende (Abtastwerte, allein stehend = PTT.lead 68 / PTT.tail 34, größer = von einem Nachbarsymbol "
             "fortgesetzt); Punkt P vor dem Sendebeginn (Abtastwerte, Takte); Annahme des Auftrags Typ 13 vor dem Sendebeginn "
             "(Takte); rahmen_fest-Tonsymbole mit Ereignis <= 1 Abtastwert neben P oder B (unsicher):")
    for n_, ms in mess.items():
        t = ms.get("ton")
        if not t or not t["aktiv"]:
            continue
        ra = 390 if R.get(n_, {}).get("mode") == 1 else 128

        def sp(v):
            return ("%d … %d" % (min(v), max(v))) if v else "-"
        z.append("  %-12s Raster %d: PTT davor %s, danach %s; Punkt P %s Abtastwerte = %s Takte; Annahme %s Takte; "
                 "unsicher %d" % (n_, ra, sorted(set(t["lead"])) or "-", sorted(set(t["tail"])) or "-",
                                  sorted(set(t["p_abst"])) or "-", sp(t["p_takte"]), sp(t["b_takte"]), t["unsicher"]))
    return z


def auswertung_c3(mess):
    """C3: Abdeckung (K17), 390/391 gegen 128, Messwerte des Auftrags kind 7 und von ue_u1_akt; Textzeilen"""
    z = []
    R = {r["name"]: r for r in szenarien_c3()}
    fall = set()
    for n_, ms in mess.items():
        for b in ms["m"].get("bloecke", []):
            if not b["aktiv"]:
                fall.add((b["art"], "inaktiv"))
            elif not b["L"]:
                fall.add((b["art"], "L 0"))
            else:
                fall.add((b["art"], "L %d" % b["L"]))
        if n_ in R and R[n_]["sz"]["rolle"] == "bs":
            for k, tr in R[n_]["sz"]["teil"].items():
                if k % 8 == 0 and tr.get("sb") is not None and not tr.get("commit", True):
                    fall.add(("SB", "ohne COMMIT"))
                if k % 8 != 0 and tr.get("sb") is not None:
                    fall.add(("SB", "sb_valid außerhalb SF0"))
    soll = {("SB", "L 192"), ("SB", "L 0"), ("SB", "inaktiv"), ("SB", "ohne COMMIT"), ("SB", "L 1"), ("SB", "L 255"),
            ("SB", "sb_valid außerhalb SF0"), ("RA", "L 102"), ("RA", "L 0"), ("RA", "L 1"), ("RA", "L 127")}
    bs_da = any(R.get(n_, {}).get("sz", {}).get("rolle") == "bs" for n_ in mess)
    ue_da = any(R.get(n_, {}).get("sz", {}).get("rolle") == "ue" for n_ in mess)
    soll = {x for x in soll if (x[0] == "SB" and bs_da) or (x[0] == "RA" and ue_da)}
    fehlt = sorted(soll - fall)
    merke("K17", "Abdeckung %s: Längen, inaktiv, L = 0 (Systemblock: ohne COMMIT, sb_valid außerhalb SF0)" % (
        "+".join(x for x, d in (("Systemblock", bs_da), ("Anfrage", ue_da)) if d)), not fehlt,
          "Fälle %s%s" % (sorted(fall), (", fehlt %s" % fehlt) if fehlt else ""))
    # Sollstrom der Blöcke (NG-Spur vor der Summe, Fenster W1, 68·(N + 1) + 1 Werte) gegen schlitz_fest.Sender S1–S4 als
    # Schlitz mit N Datensymbolen (Zellen S1 mit QPSK, Raster S2 mit Pilotzeilen 0 … N − 1, IFFT S3, Fenster S4)
    n_v, abw = 0, []
    snd = sf.Sender()
    for n_, ms in mess.items():
        if n_ not in R or not R[n_]["sz"].get("win_en", 1):
            continue
        for b in ms["m"].get("bloecke", []):
            if not b["aktiv"]:
                continue
            a = BLK[b["art"]]
            bits = np.zeros((1, sf.ZELLEN * 2), dtype=np.int64)
            if b["zellen"]:
                bits[0, :a["e"]] = b["bits"]
            zi, zq = snd.zellen(2, bits)
            if not b["zellen"]:
                zi, zq = np.zeros_like(zi), np.zeros_like(zq)
            Xr, Xi = snd.raster(zi, zq)
            xr, xi = sf.Sender.ifft(Xr[:, :a["n"] + 1], Xi[:, :a["n"] + 1])
            wr, wi = sf.Sender.fenster(xr, xi)
            p = b["p0"] * rf.SYM
            n_v += 1
            if not (np.array_equal(ms["m"]["ng_i"][p:p + wr.shape[1]], wr[0]) and
                    np.array_equal(ms["m"]["ng_q"][p:p + wi.shape[1]], wi[0])):
                abw.append((n_, b["k"]))
    if n_v:
        merke("K17", "Sollstrom Block (NG-Spur, Fenster W1) = schlitz_fest.Sender S1–S4 mit N Datensymbolen", not abw,
              "%d Blöcke verglichen, abweichend %d%s" % (n_v, len(abw), (" z. B. %s" % (abw[0],)) if abw else ""))
    for n390, n128 in (("sb_390", "sb_390_128"), ("ra_390", "ra_390_128")):
        if n390 in mess and n128 in mess:
            a, b = mess[n390], mess[n128]
            ok = (all(x[2] for x in pruef if x[1].startswith(n390 + ":") or x[1].startswith(n128 + ":")) and
                  a["n"] == b["n"] and np.array_equal(a["m"]["aus_i"], b["m"]["aus_i"]) and
                  np.array_equal(a["m"]["aus_q"], b["m"]["aus_q"]))
            merke("K17", "%s: 390/391 und 128 Takte liefern denselben Strom (beide = Modell)" % n390, ok,
                  "%d / %d Werte, Takte %d / %d" % (a["n"], b["n"], a["s"].get("CYCLES", -1), b["s"].get("CYCLES", -1)))
    z.append("Coder-Auftrag kind 7 (C3), gemessen in Takten: Dauer = Annahme bis done; Reserve = von done bis zum "
             "tx_sym_start der Referenz (dort wird das erste Blocksymbol ausgewertet):")
    je = {}
    for n_, ms in mess.items():
        for j in (ms.get("c3") or {}).get("jobs", []):
            je.setdefault((j["art"], j["raster"], j["L"]), []).append((n_, j))
    for (a, ra, L), v in sorted(je.items()):
        z.append("  %s Raster %d L %3d: Dauer %s, Reserve min %s Takte (%s, %d Aufträge)" % (
            a, ra, L, sorted(set(j["takte"] for _, j in v)),
            min([j["reserve"] for _, j in v if j["reserve"] is not None], default="-"),
            ", ".join(sorted(set(n_ for n_, _ in v))), len(v)))
    for n_, ms in mess.items():
        u1 = (ms.get("c3") or {}).get("u1")
        if u1:
            z.append("ue_u1_akt (Lauf %s, Vorlauf %d): %d Sendungen U1, Anstieg %s Abtastwerte vor DL K/49 (Empfangslage), "
                     "Flanken = Sendeentscheidung: %s" % (n_, u1["vorlauf"], u1["n"], sorted(set(u1["abst"])), u1["ok"]))
    return z


# ---------------------------------------------------------------------------------------------------- Synthese
def synth():
    vivado = os.environ.get("VIVADO", "/opt/Xilinx/Vivado/2022.2/bin/vivado")
    out = os.path.join(B, "synth")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    rc, _, sek = lauf([vivado, "-mode", "batch", "-nojournal", "-log", os.path.join(out, "vivado.log"), "-source",
                       os.path.join(HERE, "synth_ooc.tcl"), "-tclargs", NG, FN, out], os.path.join(out, "stdout.txt"),
                      cwd=out, timeout=3600)
    try:
        summe = open(os.path.join(out, "summary.txt")).read().strip()
    except OSError:
        summe = "keine summary.txt (rc=%d)" % rc
    abschnitt = "%s (make synth, %s, %.0f s, rc=%d)\nAufruf: %s\n%s\n%s" % (
        SYN_A, datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), sek, rc, AUFRUF_SYNTH, summe, SYN_E)
    try:
        text = open(ERGEBNIS).read()
    except OSError:
        text = ""
    if SYN_A + " (" in text and SYN_E in text:
        text = text[: text.index(SYN_A + " (")] + abschnitt + text[text.index(SYN_E) + len(SYN_E):]
    else:
        text = text + "\n" + abschnitt + "\n"
    with open(ERGEBNIS, "w") as f:
        f.write(text)
    for wurzel, _, dateien in os.walk(out):
        for d in dateien:
            p = os.path.join(wurzel, d)
            if os.path.getsize(p) > 1 << 20 or d.endswith(".dcp"):
                os.remove(p)
    shutil.rmtree(os.path.join(out, ".Xil"), ignore_errors=True)
    print(summe)
    return rc == 0


# ---------------------------------------------------------------------------------------------------- C4.9: Sondierung (K21)
def sond_aktiv(sz):
    """C4.9: Typ 14 ist am UE ein Sendesymbol: Tafel symtab_ng5, sw_en und ton_en (NG_CFG[6] & NG_CFG[4])"""
    return (sz["rolle"] == "ue" and sz.get("tafel") == "ng5" and int(sz.get("sw_cfg", sz.get("sw_en", 0))) == 1
            and int(sz.get("ton_cfg", 0)) == 1)


def sond_gesendet(sz, kv, kend):
    """C4.9: Unterrahmen K mit gesendeter Sondierung (UL K/32): sond im Block K geschrieben, Sendung ab k_start"""
    if not sond_aktiv(sz):
        return []
    return sorted(k for k in sz.get("sond", ()) if kv <= k < kend and k >= sz["k_start"])


def szenarien_c4s():
    """C4.9: Sondierung am UE mit Tafel symtab_ng5 (c4_naht.md §2.1, §2.2, §5.1); Sollwerte modell_c3 mit eingesetzten
    Sondiersymbolen. UE_TON = Vektor §12 Nr. 4 (sond, SR-Ton 8, Art F, sr_t1 = 0x826) bzw. ohne sond (0x822): Art F ohne
    SR und ohne Zuteilung sendet keinen Ton. Jeder Block schreibt UE_TON und liest es vorher (ton_log)."""
    rng = np.random.default_rng(20261204)
    z = [0x6000]
    L = []
    ra_v = [dict(l=102, ring=hexbytes(v["ring"])) for v in VEK_RA]

    def ue_c4(**kw):
        sz = dict(rolle="ue", win_en=1, lp_en=1, latch_lead=2, cps=128, k_start=6, ptt_lead=68, ptt_tail=34, teil={},
                  sw_en=1, tafel="ng5", c3=1, ra3={}, vorlauf=(17, 6), ton_cfg=1, ton_log=1, sond_pruef=1, sond=())
        sz.update(kw)
        return sz

    def uteil(sz, k, st=(None, None, None, None)):
        desc, nz, ul = {}, {}, 0
        for s_, x in enumerate(st):
            if x is None:
                continue
            desc[s_] = (1, x, 0)
            nz[s_] = nutz(x, z[0], rng)
            z[0] += 1
            ul |= 1 << s_
        sz["teil"][k] = dict(commit=bool(desc), ul=ul, uc=0, crc=1, desc=desc, nutz=nz, ulctrl=None)

    def ton(sz, kv, kend):
        for k in range(kv, kend):
            tr = sz["teil"].setdefault(k, dict(commit=False, ul=0, uc=0, crc=1, desc={}, nutz={}, ulctrl=None))
            tr["ton_reg"] = ue_ton_wert(sr_t1=1, qart="F", srton=8, sond=int(k in sz["sond"]))

    # (a) Raster 128 mit Vorlauf: Sondierung allein, zweimal nacheinander, mit U1 und U2 (UL 15 … 28, 34 …), in UL-SF0
    #     vor dem RA-Burst (UL 53 …) und mit U0 … U3; dazwischen Unterrahmen ohne Sondierung
    sz = ue_c4(sond=(6, 7, 8, 10, 13, 16, 17))
    uteil(sz, 6, st=(0, None, None, None))
    uteil(sz, 7, st=(None, 5, 9, None))
    sz["ra3"][8] = ra_v[0]
    uteil(sz, 8, st=(3, 12, 0, None))
    uteil(sz, 10, st=(None, None, 6, 11))
    uteil(sz, 13, st=(7, 1, 2, 4))
    sz["ra3"][16] = ra_v[1]
    uteil(sz, 16, st=(None, 9, 3, None))
    ton(sz, 6, 18)
    L.append(dict(name="sd_a", sz=sz, kend=18, mode=0, k_von=6))
    # (b) Raster 390/391 ohne Vorlauf, und derselbe Plan im Raster 128
    sz = ue_c4(cps=390, vorlauf=(0, 0), sond=(6, 8))
    sz["ra3"][8] = ra_v[0]
    uteil(sz, 7, st=(None, 6, None, None))
    uteil(sz, 8, st=(None, 4, 8, None))
    ton(sz, 6, 9)
    L.append(dict(name="sd_390", sz=sz, kend=9, mode=1, k_von=6))
    L.append(dict(name="sd_390_128", sz=dict(sz, cps=128), kend=9, mode=0, k_von=6))
    # (c) Gegenproben: ton_en = 0 (Typ 14 LEER, sond bleibt stehen) und Tafel symtab_ng4 mit ton_en = 1 (kein Typ 14)
    for name, kw in (("sd_ohne_ton", dict(ton_cfg=0)), ("sd_ng4", dict(tafel="ng4"))):
        sz = ue_c4(sond=(6, 8, 9), **kw)
        uteil(sz, 7, st=(None, 5, 9, None))
        uteil(sz, 8, st=(2, None, 6, None))
        ton(sz, 6, 11)
        L.append(dict(name=name, sz=sz, kend=11, mode=0, k_von=6))
    return L


def pruefe_sond(run, m, s, lg):
    """C4.9: Sondierung je Lauf (K21): Symbol-Aufträge UL 32, PTT-Vorschau (la_on am Punkt P), ue_sond_done am Punkt B,
    ue_sond_st, ue_sond_akt (Punkt P bis Latch-Punkt mit lat_last, §17 B14), UE_TON.sond/.sond_st gelesen;
    Rückgabe [(Name, ok, Wert)]"""
    sz = run["sz"]
    kv, kend = run["k_von"], run["kend"]
    ll, V = sz.get("latch_lead", 2), sz.get("ptt_lead", 68) + 1
    an = sond_aktiv(sz)
    eff = sond_gesendet(sz, kv, kend)
    P = lambda k: rf._pos(k, SOND_SYM) - rf.SYM - V              # noqa: E731  Punkt P (pt-Ereignis)
    B = lambda k: rf._pos(k, SOND_SYM - 1)                        # noqa: E731  Punkt B (tx_sym_start von UL 31)
    erg = []
    # Symbol-Aufträge UL 32 (Bit 4 pn_reset ausgeblendet)
    abw = []
    for k in range(kv, kend):
        o = lg["orders"].get(rf._pos(k, SOND_SYM))
        soll = (int(k in eff), 0, 0xE0C if an else 0x000)
        if o is None or (o[0], o[1], o[2] & 0xFEF) != soll:
            abw.append((k, o, soll))
    erg.append(("Symbol-Aufträge UL 32 (send, cells, Eintrag) = Modell (Typ 14 nur mit ton_en und symtab_ng5)",
                not abw, "%d Aufträge, gesendet %d, abweichend %d%s" % (kend - kv, len(eff), len(abw),
                                                                      (" z. B. %s" % (abw[0],)) if abw else "")))
    # PTT-Vorschau am Punkt P (68 + V vor dem Sendebeginn von UL 32)
    ist = [(p_, la) for p_, la, cyc in lg["sp"] if P(kv) <= p_ < kend * rf.SF_SMP]
    soll = [(P(k), int(k in eff)) for k in range(kv, kend)]
    erg.append(("PTT-Vorschau UL 32: la_on = sond am Punkt P (68 + V vor dem Sendebeginn)", ist == soll,
                "%d Ereignisse (Modell %d), la_on %d (Modell %d)" % (len(ist), len(soll), sum(x[1] for x in ist),
                                                                     sum(x[1] for x in soll))))
    # ue_sond_done am Punkt B (tx-Auswertung von UL 32 = tx_sym_start von UL 31)
    ist = [p_ for p_, cyc in lg["sn"]]
    soll = [B(k) for k in eff]
    erg.append(("ue_sond_done: ein Puls je gesendeter Sondierung am Punkt B (UL 31)",
                ist == soll and s.get("N_SOND_DONE", -1) == len(eff),
                "%s Pulse (Modell %d), Lagen gleich: %s" % (s.get("N_SOND_DONE"), len(eff), ist == soll)))
    # ue_sond_st (Register, neu je Punkt B)
    st, soll = 0, []
    if an:
        for k in range(kv, kend):
            v = int(k in eff)
            if v != st:
                soll.append((v, B(k)))
                st = v
    ist = [(v, p_) for v, p_, cyc in lg["ss"]]
    erg.append(("ue_sond_st: Wechsel an den Punkten B = Modell", ist == soll, "%d Wechsel (Modell %d)" % (len(ist), len(soll))))
    # ue_sond_akt (Klasse KS): Punkt P bis zum Latch-Punkt mit lat_last (lt-Ereignis von UL 63)
    ist = [(v, p_) for v, cyc, p_, prx in lg["sa"]]
    soll = []
    for k in eff:
        soll += [(1, P(k)), (0, rf._pos(k, 63) - ll * rf.SYM - V)]
    erg.append(("ue_sond_akt: Anstieg am Punkt P, Abfall am Latch-Punkt mit lat_last (§17 B14)", ist == soll,
                "%d Flanken (Modell %d)%s" % (len(ist), len(soll), "" if ist == soll else " ist %s soll %s" % (
                    ist[:4], soll[:4]))))
    # UE_TON am Anfang jedes Blocks: sond (rwhc, von ue_sond_done gelöscht), sond_st
    reg, st, abw, n = 0, 0, [], 0
    for k in range(kv, kend):
        tr = sz["teil"].get(k)
        if tr is None or tr.get("ton_reg") is None:
            continue
        v = lg["logs"].get(TAG_UE_TON + k)
        soll_v = reg | (UE_TON_SOND_ST if st else 0)
        n += 1
        if v is None or (v & (UE_TON_SOND | UE_TON_SOND_ST)) != soll_v:
            abw.append((k, None if v is None else hex(v), hex(soll_v)))
        reg = tr["ton_reg"] & UE_TON_SOND
        if an:
            gesendet = k in eff
            assert gesendet == bool(reg and k >= sz["k_start"]), "Modell: Sondierung K %d" % k
            st = int(gesendet)
            if gesendet:
                reg = 0
    erg.append(("UE_TON gelesen: sond gelöscht nach der Sondierung (sonst stehen), sond_st = Modell", n > 0 and not abw,
                "%d Lesezugriffe, abweichend %d%s" % (n, len(abw), (" z. B. %s" % (abw[0],)) if abw else "")))
    # Sendestrom an UL 32: tx_first bleibt 0, PTT deckt UL 32 (Werte vergleicht schon K4 gegen modell_c3)
    erg.append(("Modell: Sondiersymbole im Sollstrom (UL 32, ohne tx_first)",
                all(m["perioden"][(k - kv) * 64 + SOND_SYM]["typ"] == 14 for k in eff) and
                not any(m["aus_first"][(k - kv) * rf.SF_SMP + SOND_SYM * rf.SYM + j] for k in eff for j in range(1, 3)),
                "%d Sondiersymbole" % len(eff)))
    return erg


def k21_tafel():
    """C4.9: symtab_ng5 = symtab_ng4 mit genau 2 Worten (Naht §2.1) und = ng/rtl/rom/symtab_ng5.hex (C4.3); Referenz des
    Sondiersymbols = schlitz_ref.hex auf den 22 geraden Trägern; UE_TON-Wert §12 Nr. 4"""
    alt_ok = all(SYMTAB4[t_ * 64 + q_] == a_ for (t_, q_), (a_, _) in SYMTAB5_AENDERUNG.items())
    diff = [a for a in range(256) if SYMTAB5[a] != SYMTAB4[a]]
    nb = [(SYMTAB5[t_ * 64 + 31], SYMTAB5[t_ * 64 + 33]) for t_ in (2, 3)]
    merke("K21", "symtab_ng5 = symtab_ng4 mit genau 2 Worten (UL/UL-SF0 32 = 0xE0C, Naht §2.1), UL 31/33 LEER",
          alt_ok and len(diff) == 2 and nb == [(0, 0), (0, 0)], "geändert %d, alte Werte 0: %s, Nachbarn %s" % (
              len(diff), alt_ok, nb))
    w = lies_hex(os.path.join(RTL, "rom", "symtab_ng5.hex"))
    merke("K21", "ng/rtl/rom/symtab_ng5.hex (C4.3) = symtab_ng5 (Naht §2.1)", w == SYMTAB5,
          "fehlt" if w is None else "%d Worte, abweichend %d" % (len(w), sum(1 for a, b in zip(w, SYMTAB5) if a != b)
                                                                + abs(len(w) - 256)))
    ref = lies_hex(os.path.join(RTL, "rom", "schlitz_ref.hex")) or []
    gerade = [b_ for b_ in list(range(42, 64, 2)) + list(range(2, 24, 2))]
    ok = (list(sf.BIN[sf.GERADE_I]) == gerade and len(ref) == 22 and
          all((ref[j] & 1) == (sf.REF_A[j] < 0) and ((ref[j] >> 1) & 1) == (sf.REF_B[j] < 0) for j in range(22)))
    merke("K21", "Sondiersymbol = Referenz Typ 11: 22 gerade Träger −22 … +22, Vorzeichen = schlitz_ref.hex (Naht §2.2)",
          ok, "Plätze %s, Folge %d Worte" % (list(sf.BIN[sf.GERADE_I]) == gerade, len(ref)))
    v = ue_ton_wert(sr_t1=1, qart="F", srton=8, sond=1)
    merke("K21", "UE_TON mit sond, SR-Ton 8, Art F, sr_t1 = 0x0000_0826 (Naht §12 Nr. 4)", v == 0x826, "0x%08X" % v)


def stufe3():
    """C3.19 (Stufe 3 „Abbau“, c3_naht.md §8.3): die Teile des Prüfstands, die der Abbau der alten Kanäle betrifft, ohne
    Mutanten. Lint (K1), Modell-Selbsttest (K2), Bau (K3), Prüfvektoren (K18), Tafel symtab_ng4 (K19) und die Läufe sb_* und
    ra_* (K17) mit symtab_ng4 bzw. sw_en = 0. Die Läufe des Bestands (symtab_ng1), sw_* (symtab_ng2), ton_* und sb_ng3
    (symtab_ng3) senden mit den alten Kanälen DLCTRL, Sync-Info, ULCTRL und RA_REQ, die es ab Stufe 3 nicht mehr gibt –
    ihr Modell (rahmen_fest) erwartet sie weiter; sie laufen nicht. Ergebnis build/ergebnis_s3.txt, Schlusszeile
    NG_TB_RESULT tx_top_s3 PASS|FAIL checks=<n> failed=<m>."""
    global pruef
    pruef = []
    os.makedirs(LOG, exist_ok=True)
    os.makedirs(LAUF, exist_ok=True)
    zusatz = []
    try:
        k1_lint()
        k2_modell()
        k18_vektoren()
        zusatz += k19_tafel()
        exe, rc, sek = bau(os.path.join(B, "obj_dir"), os.path.join(LOG, "verilator_bau.log"))
        merke("K3", "Verilator-Bau tb_tx_top", exe is not None, "rc=%d, %.0f s" % (rc, sek))
        if exe:
            c3l = [r for r in szenarien_c3() if r["name"] != "sb_ng3"]
            for rolle in ("bs", "ue"):
                _, mess = laeufe_fahren(exe, [r for r in c3l if r["sz"]["rolle"] == rolle], kenn="K17")
                zusatz += auswertung_c3(mess)
            if "--ohne-sond" not in sys.argv:                        # C4.9: Sondierung (K21)
                k21_tafel()
                zeilen, _ = laeufe_fahren(exe, szenarien_c4s(), kenn="K21")
                zusatz += ["C4.9 Sondierung: " + z_ for z_ in zeilen]
    except Exception as e:                                           # noqa: BLE001
        import traceback
        traceback.print_exc()
        merke("K0", "Ablauf stufe3", False, "Ausnahme: %r" % e)
    finally:
        aufraeumen()
    nf = sum(1 for p_ in pruef if not p_[2])
    zeile = "NG_TB_RESULT tx_top_s3 %s checks=%d failed=%d" % ("PASS" if nf == 0 else "FAIL", len(pruef), nf)
    with open(os.path.join(B, "ergebnis_s3.txt"), "w") as f:
        for p_ in pruef:
            f.write("%-4s %-4s %s | %s\n" % (p_[0], "OK" if p_[2] else "FAIL", p_[1], p_[3]))
        for z_ in zusatz:
            f.write(z_ + "\n")
        f.write(zeile + "\n")
    print(zeile, flush=True)
    return nf == 0


if __name__ == "__main__":
    if "--stufe3" in sys.argv:                                       # C3.19
        sys.exit(0 if stufe3() else 1)
    if "--synth" in sys.argv:
        sys.exit(0 if synth() else 1)
    if "--teil" in sys.argv:
        t_ = int(sys.argv[sys.argv.index("--teil") + 1])
        sys.exit(0 if schritt(t_, *TEIL_MUT.get(t_, (0, None))) else 1)
    if "--abschluss" in sys.argv:
        sys.exit(0 if abschluss() else 1)
    nur = None
    if "--nur" in sys.argv:
        nur = sys.argv[sys.argv.index("--nur") + 1].split(",")
    sys.exit(0 if alles(nur, "--ohne-mutanten" not in sys.argv) else 1)
