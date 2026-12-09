#!/usr/bin/env python3
"""sync_ablauf.py – Ablaufmodell der neuen Ablaufsteuerung ng_slotctl von HNAP-NG (Meilenstein C3, Arbeitspaket C3.2):
Symbolraster aus der Empfangszeitlinie von hnap_timebase, Zustände des UE (Ruhe, Suche, folgt, Neusuche) und der BS
(läuft, RA-Suche), Freilauf der Synchronisation, Annahmefenster, RA mit rach_timing, Zähler und SYNC_ST.

Verbindliche Rechenvorschrift für ng/rtl/ng_slotctl.v (C3.7) nach der C3-Naht ng/fpga/c3_naht.md §3.1–§3.4, §9, §15
Nr. 7. Gerechnet wird nur mit ganzen Zahlen, in Abtastwerten und Ereignissen. Gelesen dazu (nicht geändert):
fpga_ng/rtl/hnap_timebase.v (Empfangszeitlinie, Epochenbefehl, rx_sym_start), fpga_ng/rtl/hnap_sync.v (Steuerung, acq,
active, ev_*), fpga_ng/rtl/hnap_slotctl.v, hnap_slotctl_bs.v (Vorgänger), fpga/model/hnap_fxp/sync.py (Detektor; dieses
Modell rechnet ihn nicht nach, seine Ereignisse sind hier der Stimulus). Messung dazu: ng/sim/sync_messung.py.

Aufrufe (immer mit OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1; kein numpy nötig):
  python3 sync_ablauf.py --selbsttest          Prüfgruppen 1–9, deterministisch, wenige Sekunden; Schlusszeile
                                               „SYNC_ABLAUF PASS <n> Prüfungen“ bzw. „SYNC_ABLAUF FAIL <n> Prüfungen“
  python3 sync_ablauf.py --vektoren ORDNER     Prüfvektoren: je Fall ORDNER/<name>/stim.txt und soll.txt, dazu
                                               ORDNER/faelle.txt (für ng/tb/slotctl/vek/)
  python3 sync_ablauf.py --soll STIM AUS       rechnet zu einer Stimulusdatei (auch einer vom Prüfstand mitgeschriebenen)
                                               die Solldatei
Für andere Programme: Ablauf (Modell), Zeitbasis, lies_stimulus, spiele, faelle, schreibe_vektoren, VORGABE, s32, sat8.

==================================================================================================== Zeit und Reihenfolge
  t        Abtastnummer = t_abs von hnap_timebase (zählt ab 0 mit dem ersten Abtastwert; Indizes an hnap_sync und in
           cur_base sind die unteren 32 bit). „Im Abtastwert t“ = von tb_stb des Abtastwerts t bis vor tb_stb von t + 1.
  Takt t   („Tick“) Im Takt tb_stb des Abtastwerts t gelten rx_frame/rx_sf/rx_sym/rx_smp und rx_sym_start; rb_t_wr
           wird t + 1. Alles, was das Modell „im Abtastwert t“ tut, folgt NACH dem Tick von t.
  Ein Stimulus mit der Zeit t wirkt im Abtastwert t (nach dessen Tick), mehrere mit gleichem t in Dateireihenfolge.
  Ereignisse verschiedener Art im selben Schritt gelten als gleichzeitig; die Reihenfolge in der Solldatei ist die des
  Modells (unten je Übergang genannt). Der Prüfstand darf je Ereignisart getrennt vergleichen.
  Zeitmarke: bindend ist t für sym-Zeilen (Tick). Bei den übrigen Ereignissen sind Inhalt und Reihenfolge bindend.
  Ein Prüfstand, der Stimuli mitschreibt (echtes hnap_sync), nimmt als t den Wert von t_abs[31:0] in dem Takt, in dem
  ng_slotctl den Puls übernimmt (im Takt von tb_stb ist das schon der neue Abtastwert; dessen Symbolereignis sieht
  dann noch den alten Zustand – wie im Modell: erst der Tick, dann der Stimulus). Von t hängen zwei Dinge ab:
  sy_start_n der freien Suche = t + 63 und die Sperre (E10) bei t + 1.

==================================================================================================== Empfangszeitlinie
  Klasse Zeitbasis = rx-Zeitlinie von hnap_timebase (hnap_timebase.v:17-26, 44-48, 243-252, 494-520, 569-570), als
  lineare Lage P(t) = (t + E) mod 2^16·34 816; Rahmen = P div 34 816, Symbol im Rahmen idx = (P mod 34 816) div 68
  (sf = idx div 64, sym = idx mod 64), smp = P mod 68.
    BS:  E = −(34·68 + RX_OFFSET_SMP)   (rx = tx − (34·68 + RX_OFFSET_SMP), tx = t; hnap_timebase.v:22, 222, 326)
    UE:  E = 0 bis zum ersten Epochenbefehl. Epochenbefehl mit epoch_t (48 bit): Lage von epoch_t wird (sf 0, sym 62,
         smp 0): E_Rahmenteil = (62·68 − epoch_t) mod 34 816; Rahmenzahl von E bleibt, außer der Symbolteil von E
         springt um mehr als 256 Symbole vor (dann − 1) oder zurück (dann + 1) – so zählt rx_frame stetig weiter
         (hnap_timebase.v:243-252). Kein Effekt bei |t − epoch_t| ≥ 65 536 (epoch_err) oder an der BS.
         Der neue Versatz gilt ab dem Abtastwert „wirk“ (Stimulusfeld; hnap_timebase.v:57-60: ein Befehl, der bis 20
         Takte nach tb_stb von t anliegt, wirkt ab t + 1). Prüfstand mit echtem hnap_sync: wirk = t_abs des ersten
         tb_stb mit rx_jump nach dem Epochenbefehl; gibt es keinen (Epoche unverändert), ist wirk ohne Bedeutung.
  rx_sym_start je Abtastwert t (erwartet = Lage von t − 1 plus 1):
    erster Abtastwert überhaupt oder nach einem Neustart (tb_restart): Puls genau bei smp = 0; ann ← idx.
    großer Sprung (Lage weicht um mehr als 67 Abtastwerte von erwartet ab): Puls genau bei smp = 0; ann ← idx.
    sonst (kein oder kleiner Sprung): Puls genau dann, wenn (idx − ann) mod 512 in 1 … 255; dann ann ← idx.
    Folge für den Epochenbefehl der Neusuche (|d| ≤ fenster ≤ 63, immer „klein“): jedes Symbol wird genau einmal
    gemeldet. Rückt die Epoche vor (d < 0) und wirkt der Befehl, bevor das alte Raster SF0/62 erreicht, kommt der Puls
    von SF0/62 mitten im Symbol (smp > 0) – deshalb cur_base = t − rx_smp. Wirkt er danach, behält SF0/62 die alte
    Basis, und SF0/63 beginnt d Abtastwerte früher. Rückt die Epoche zurück (d > 0), wird SF0/62 um d länger.
  Nach dem ersten Fang (Zustand 1 → 2) ist der Sprung in der Regel groß: SF0/62 wird nicht gemeldet, das erste
  Symbolereignis ist SF0/63 bei s + 69.

==================================================================================================== Eingänge (Stimulus)
  rolle        "ue" | "bs" (role_ue; fest je Lauf)                 rx_offset   RX_OFFSET_SMP (s16, nur BS)
  rx_en        CTRL.rx_enable (Pegel)                              halt, fenster, ra_vorw   NG_SYNC[4:0], [13:8], [16]
  ktx_n, ktx_dtheta   Empfangskontext (Pegel; Vorwert des CFO-Filters der Neusuche)
  akq(s, cfo, e, wirk)   sy_acq mit sy_acq_n = s, sy_cfo, sy_rssi_e; wirk siehe oben (Vorgabe t + 1)
  ende()       sy_active fällt ohne Akquisition (Grenze lim_n erreicht)
  det()        sy_ev_valid mit sy_ev_kind = 1 (SEEK-Detektion)     s1fehl()   sy_ev_valid mit sy_ev_reset = 1
  neu()        ng_sync_neu (NG_SYNC[31] geschrieben)               abbruch()  ng_abbruch (tb_restart; die Zeit beginnt
                                                                              mit dem nächsten Abtastwert neu bei 0)

==================================================================================================== Ausgänge (Ereignisse)
  ("sym", t, basis, rahmen, sf, sym)              st_req mit cur_base = t − rx_smp (32 bit), cur_frame, cur_sf, cur_sym
  ("start", t, start_n, lim_en, lim_n, filt_en, cfo_prev)   sy_start mit sy_start_n, sy_lim_en, sy_lim_n, sy_cfo_filt_en,
                                                  sy_cfo_prev (bei lim_en = 0 ist lim_n, bei filt_en = 0 cfo_prev ohne
                                                  Bedeutung: Soll 0, nicht zu vergleichen)
  ("stop", t)                                     sy_stop
  ("epoche", t, epoch_t)                          epoch_stb mit epoch_t = t_abs + sext32((s + 1) − t_abs[31:0]) (48 bit)
  ("ra", t, n0, rahmen, timing, cfo)              ra_stb mit ra_n0 = s + 1, ra_frame, ra_timing (s16), ra_cfo
  ("akq", t)  ("gewinn", t)  ("verlust", t)       ev_acq, ev_gain, ev_loss
  ("zaehl", t, i)                                 Puls cnt_sy[i]: 0 Rahmen ohne angenommene Akquisition, 1 Akquisition
                                                  verworfen, 2 Verlust, 3 SEEK-Detektion, 4 S1-Reihe ohne Akquisition
  Register (Ablauf.zustand()): zustand, synced, synced_once, frei, dt, dt_abgel, letzte, sync_st = {letzte[2:0],
  dt_abgel[7:0], dt[7:0], zustand[2:0], frei[4:0]}, sync_t, sync_e, sync_cfo, sync_cfo_roh, Zählerstände n_akq
  (= CNT_SYNC), n_frei, n_abgel, n_verlust, n_det, n_s1fehl (= CNT_SYNC_FREI … CNT_SYNC_S1FEHL), b48, soll.

==================================================================================================== Symbolraster (§3.2)
  Mit jedem rx_sym_start bei rx_en und (BS oder synced): Ereignis sym; (rahmen, sf, sym) gleich dem zuletzt
  ausgegebenen Symbolereignis → übergangen (Sperre). Danach bei (sf 0, sym 48) der Übergang der Rolle (unten).
  Im Takt von ng_abbruch wird kein Symbolereignis ausgegeben (E1); ebenso nicht im Abtastwert nach dem Fang aus
  Zustand 1 (E10).

==================================================================================================== Zustände UE (§3.3)
  0 Ruhe      rx_en = 1 und mindestens ein Abtastwert geschrieben (rb_t_wr ≠ 0) → start(t + 63, 0, –, 0, –) → 1
              (t + 63 = rb_t_wr − 1 + 63; beim ersten Abtastwert also 63)
  1 Suche     akq(s) im Abtastwert t: epoche(s + 1); sync_t/sync_e/sync_cfo ← s/e/cfo; synced ← 1; synced_once ← 1;
              frei ← 0; Ereignisse epoche, akq, gewinn → 2; das rx_sym_start von t + 1 wird übergangen (E10)
  2 folgt     sym (sf 0, sym 48) mit basis b: b48 ← b; soll ← b + 952; start(b, 1, b + 1087, 1, ktx_n ≠ 0 ? ktx_dtheta
              : sync_cfo) → 3
  3 Neusuche  akq(s), d = (s + 1) − soll als s32:
                |d| ≤ fenster: epoche(s + 1); sync_* ← …; frei ← 0; dt ← d; letzte ← 1; Ereignisse epoche, akq → 2
                sonst:         dt_abgel ← sat8(d); zaehl 1; letzte ← 2; weiter wie „verfehlt“
              ende(): letzte ← 4; weiter wie „verfehlt“
              verfehlt: frei ← min(frei + 1, 31); zaehl 0; frei > halt → Verlust, sonst → 2
              sym (sf 0, sym 48): wie in Zustand 2 (E3)
  Verlust     synced war 1: synced ← 0, Ereignis verlust, zaehl 2 (E4). Sperre des Symbolrasters gelöscht.
              start(t + 63, 0, –, 0, –) → 1. frei, dt, dt_abgel, letzte bleiben stehen.
  1, 2, 3     neu(): wie Verlust.  abbruch(): wie Verlust, im ersten Abtastwert der neuen Zählung (t = 0 → start 63).
              rx_en = 0: Ereignis stop, wenn die Suche läuft (Zustand 1 oder 3); synced ← 0 ohne Ereignis; → 0
  In jedem Zustand: akq → sync_cfo_roh ← cfo (auch verworfen, auch außerhalb der Zustände 1 und 3; sonst dort ohne
  Wirkung); det() → zaehl 3; s1fehl() → zaehl 4.

==================================================================================================== Zustände BS (§3.4)
  0           rx_en = 1 → 4 (ohne Bedingung an rb_t_wr)
  4 läuft     sym (sf 0, sym 48) mit basis b, Rahmen f: b48 ← b; ra_rahmen ← f; start(b + 63, 1, b + 1087, 0, –) → 5
  5 RA-Suche  akq(s): sync_* ← …; Ereignis akq; rt = (s − b48) − 339 als s32:
                −16 ≤ rt ≤ 64: Ereignis ra(s + 1, ra_rahmen, rt, cfo); dt ← rt; letzte ← 1 (E6)
                sonst:         zaehl 1; dt_abgel ← sat8(rt); letzte ← 2
              → 4
              ende(): letzte ← 4 → 4.   sym (sf 0, sym 48): wie in Zustand 4 (E3)
  4, 5        rx_en = 0 oder abbruch(): Ereignis stop in Zustand 5 (E5); → 0; mit rx_en = 1 sofort wieder → 4
  synced, synced_once, gewinn, verlust, frei, zaehl 0 und zaehl 2 gibt es an der BS nicht (frei = 0).

==================================================================================================== Entscheidungen
  Wo die Naht eine Einzelheit offen lässt (gemeldet in der Übergabe C3.2):
  (E1) ng_abbruch hat Vorrang vor dem Symbolereignis desselben Takts (das Ereignis entfällt; ng_rst setzt die
       Empfänger hinter ng_slotctl in diesem Takt ohnehin zurück, ng_rx_chain.v „Neustart des NG-Zweigs“).
  (E2) cnt_sy[4] = sy_ev_valid ∧ sy_ev_reset: ev_reset ist in hnap_sync kein Puls, es steht bis zum nächsten Ereignis
       (hnap_sync.v:828, 886). cnt_sy[3] = sy_ev_valid ∧ (sy_ev_kind = 1).
  (E3) (sf 0, sym 48) in Zustand 3 bzw. 5 (kommt nur vor, wenn hnap_sync das Ende der Suche nicht meldet): neuer Start
       wie aus Zustand 2 bzw. 4, ohne Zählerpuls – so ist die Regel für sym 48 in beiden Zuständen dieselbe.
  (E4) „wie Verlust“ aus Zustand 1 (neu, abbruch): neuer Suchstart, aber weder ev_loss noch cnt_sy[2] (synced ist 0).
  (E5) sy_stop nur, wenn nach dem Zustand eine Suche läuft: UE 1 und 3, BS 5 (Naht §3.4 nennt sy_stop für 4 und 5).
  (E6) BS: dt ← rach_timing der angenommenen RA-Akquisition, letzte = 1/2/4 wie am UE (angenommen/verworfen/keine);
       die Naht belegt an der BS nur dt_abgel.
  (E7) Die Sperre gegen doppelte Symbolereignisse vergleicht mit dem zuletzt AUSGEGEBENEN Ereignis; sie wird beim
       Verlust, in Zustand 0 und beim Abbruch gelöscht (nach einem neuen Fang gilt ein neues Raster).
  (E8) halt = 31: frei hält bei 31 und wird nie größer als halt – kein Verlust durch Freilauf (nur neu, abbruch,
       rx_en). Folgt aus dem Wortlaut der Naht (erst begrenzen, dann vergleichen).
  (E9) akq in den Zuständen 0, 2, 4 ändert nur sync_cfo_roh. Das kann vorkommen: trifft sy_start eine Auswertung von
       hnap_sync in deren letztem Takt, kommt deren acq noch einen Takt nach dem Start (hnap_sync.v:816-818, 899-907).
  (E10) Nach dem Fang aus Zustand 1 im Abtastwert t wird das rx_sym_start des Abtastwerts t + 1 nicht ausgegeben.
       Grund: der Epochenbefehl wirkt ab t + 1 oder, wenn er später als rund 20 Takte nach tb_stb kommt, erst ab t + 2
       (hnap_timebase.v:57-60); im zweiten Fall gilt bei t + 1 noch das ALTE Raster, und ein Symbolbeginn dort gäbe mit
       synced = 1 ein Ereignis mit falscher Basis und falscher Symbolnummer (1/68 der späten Befehle). Ein richtiges
       Ereignis geht dabei nicht verloren: das neue Raster steht bei t + 1 mitten in SF0/62 (die Meldung kommt nie im
       Abtastwert s selbst). RTL: ein Merker, gesetzt mit dem Epochenbefehl aus Zustand 1, gelöscht mit dem nächsten
       tb_stb, dessen rx_sym_start er sperrt. Für die Neusuche (Zustand 3) gibt es das nicht – dort läuft das alte
       Raster bis zum Wirken des Befehls richtig weiter.
  Hinweise für C3.7 (kein Teil des Modells): sy_active steigt erst zwei Takte nach sy_start (hnap_sync.v:466-469,
  900-902); „ende“ ist die fallende Flanke von sy_active ohne gleichzeitiges sy_acq. Stimuli im Prüfstand mit Ersatz
  für hnap_sync 2 … 10 Takte nach tb_stb geben, dann gilt wirk = t + 1 (so sind alle Fälle von --vektoren gebaut).
  sy_start_n der freien Suche: t_abs[31:0] + 63 im Takt der Entscheidung – gleich rb_t_wr − 1 + 63 der Naht außer im
  Takt von tb_stb (dort hinkt rb_t_wr einen Takt nach) und gleich nach ng_abbruch (rb_t_wr steht noch auf dem alten
  Wert, t_abs ist schon 0); die Bedingung rb_t_wr ≠ 0 für den Start aus der Ruhe bleibt.

==================================================================================================== Vektorformat
  Textdateien, ein Eintrag je Zeile, Felder durch Leerzeichen getrennt, „#“ leitet einen Kommentar ein. Zahlen dezimal
  (auch negativ) oder mit 0x hexadezimal – beides lesen (strtoll mit Basis 0).
  stim.txt
    kopf rolle=<ue|bs> rx_en=<0|1> halt=<0…31> fenster=<0…63> ra_vorw=<0|1> rx_offset=<s16> ktx_n=<0…15>
         ktx_dtheta=<u32>            genau eine Zeile, zuerst: Rolle und Pegel vor dem ersten Abtastwert
    lauf <t>                         Zeit bis einschließlich Takt t laufen lassen (nur Zustandszeile)
    akq <t> <s> <cfo> <e> <wirk>     sy_acq im Abtastwert t: sy_acq_n, sy_cfo (u32), sy_rssi_e (u38), wirk (≥ t + 1)
    ende <t>                         sy_active fällt ohne sy_acq
    det <t> | s1fehl <t>             sy_ev_valid mit sy_ev_kind = 1 | mit sy_ev_reset = 1 (sy_ev_kind = 4)
    neu <t>                          Puls ng_sync_neu
    rx_en <t> <0|1>                  Pegel rx_en
    reg <t> <halt> <fenster> <ra_vorw>   Pegel ng_sync = {ra_vorw, fenster[5:0], halt[4:0]}
    ktx <t> <n> <dtheta>             Pegel ktx_n, ktx_dtheta
    abbruch <t>                      nach dem Abtastwert t reißt der Strom ab: der nächste Abtastwert hat t_abs = 0 und
                                     kommt mit ng_abbruch; alle folgenden Zeiten zählen neu
  soll.txt (je Stimuluszeile: erst die Ereignisse, die bis zu ihrem Ende anfallen, dann eine Zeile zst)
    sym <t> <basis> <rahmen> <sf> <sym>
    start <t> <start_n> <lim_en> <lim_n> <filt_en> <cfo_prev>
    stop <t>
    epoche <t> <epoch_t>
    ra <t> <n0> <rahmen> <timing> <cfo>
    akq <t> | gewinn <t> | verlust <t>
    zaehl <t> <i>
    zst <nr> <t> <zustand> <synced> <synced_once> <frei> <dt> <dt_abgel> <letzte> <sync_st> <sync_t> <sync_e>
        <sync_cfo> <sync_cfo_roh> <n_akq> <n_frei> <n_abgel> <n_verlust> <n_det> <n_s1fehl>
                                     nr = Nummer der Stimuluszeile ab 0 (ohne kopf), t = Zeit nach dem Schritt (−1
                                     nach abbruch, bis der erste Abtastwert der neuen Zählung gelaufen ist);
                                     dt, dt_abgel als s8 dezimal; sync_st, sync_e, sync_cfo, sync_cfo_roh hexadezimal
  faelle.txt: je Fall eine Zeile „<name> rolle <r> schritte <n> ereignisse <m> – <Inhalt>“.
"""
import os
import sys

sys.dont_write_bytecode = True

# ---------------------------------------------------------------------------------------------------- Raster
SYM = 68                                          # Abtastwerte je Symbol
SYM_RAHMEN = 512                                  # Symbole je Rahmen (8 Unterrahmen zu 64)
RAHMEN = SYM * SYM_RAHMEN                         # 34 816 Abtastwerte
RAUM = RAHMEN << 16                               # Lagen der Zeitlinie: 2^16 Rahmen (hnap_timebase: 25 bit Symbolzahl)
M32 = (1 << 32) - 1
M48 = (1 << 48) - 1
UL_SHIFT = 34                                     # UL liegt 34 Symbole hinter DL (hnap_timebase.v:138)
EPOCHE_LAGE = 62 * SYM                            # Epoche = (sf 0, sym 62, smp 0)
SUCH_SYM = 48                                     # (sf 0, sym 48): Beginn von Neusuche und RA-Fenster
B48_LAGE = SUCH_SYM * SYM
SOLL_ABSTAND = (62 - SUCH_SYM) * SYM              # 952: Soll-Epoche = b48 + 952
LIM_ABSTAND = 16 * SYM - 1                        # 1087: letzter Abtastwert von sym 63
START_RUHE = 63                                   # erste SEEK-Auswertung beim ersten Index + 63
BS_START = 63                                     # RA-Suche: start_n = b48 + 63
RT_OFF = 339                                      # rach_timing = (s − b48) − 339
RT_MIN, RT_MAX = -16, 64                          # Bereich mit Auftrag Form 3 (Naht §0 Nr. 14)
FREI_MAX = 31

Z_RUHE, Z_SUCHE, Z_FOLGT, Z_NEUSUCHE, Z_LAEUFT, Z_RASUCHE = range(6)
Z_NAME = ("Ruhe", "Suche", "folgt", "Neusuche", "läuft", "RA-Suche")
L_ANGENOMMEN, L_VERWORFEN, L_KEINE = 1, 2, 4
C_FREI, C_ABGEL, C_VERLUST, C_DET, C_S1FEHL = range(5)
VORGABE = dict(halt=16, fenster=4, ra_vorw=1)     # Rücksetzwert NG_SYNC 0x0001_0410 (Naht §9)


def s32(x):
    """untere 32 bit als Zahl mit Vorzeichen"""
    x &= M32
    return x - (1 << 32) if x >> 31 else x


def sat8(x):
    return -128 if x < -128 else (127 if x > 127 else x)


# ---------------------------------------------------------------------------------------------------- Zeitlinie
class Zeitbasis:
    """Empfangszeitlinie von hnap_timebase (Kopf, „Empfangszeitlinie“). tick(t) ist für aufsteigende t zu rufen; Takte
    ohne Besonderheit dürfen ausgelassen werden (naechster nennt den nächsten Takt, der nicht ausgelassen werden darf)."""

    def __init__(self, ue, rx_offset=0):
        self.ue = bool(ue)
        self.e = 0 if ue else (-(UL_SHIFT * SYM) - rx_offset) % RAUM      # wirksamer Versatz
        self.e_reg = self.e                       # zuletzt befohlener Versatz (e_r)
        self.t_wirk = None                        # ab diesem Abtastwert gilt e_reg
        self.gueltig = False                      # tb_valid und kein Neustart offen
        self.ann = 0                              # zuletzt gemeldeter Symbolindex im Rahmen (rx_ann_r)
        self.tz = -1                              # letzter eingerechneter Abtastwert
        self.p_tz = 0                             # seine Lage
        self.n_fehl = 0                           # epoch_err

    def lage(self, t):
        return (t + self.e) % RAUM

    @staticmethod
    def teile(p):
        """Lage → (Rahmen, sf, sym, smp)"""
        r = p % RAHMEN
        return p // RAHMEN, r // (64 * SYM), (r // SYM) & 63, r % SYM

    def epoche(self, epoch_t, t_jetzt, t_wirk):
        """Epochenbefehl im Abtastwert t_jetzt; → True, wenn er angenommen ist"""
        d = t_jetzt - epoch_t
        if not self.ue or not -65536 <= d < 65536:
            self.n_fehl += 1
            return False
        e_in = (EPOCHE_LAGE - epoch_t) % RAHMEN
        dq = e_in // SYM - (self.e_reg % RAHMEN) // SYM
        f = self.e_reg // RAHMEN + (-1 if dq > 256 else (1 if dq < -256 else 0))
        self.e_reg = (f % 65536) * RAHMEN + e_in
        self.t_wirk = t_wirk
        return True

    def neustart(self):
        """tb_restart: die Zählung beginnt mit dem nächsten Abtastwert bei 0, der Versatz bleibt"""
        self.gueltig = False
        self.tz = -1
        if self.t_wirk is not None:
            self.e = self.e_reg
            self.t_wirk = None

    def naechster(self, t_ab, nur48=False):
        """kleinstes t ≥ t_ab, dessen Takt gerechnet werden muss: Symbolgrenze (nur48: Grenze von (sf 0, sym 48)),
        Wechsel des Versatzes oder erster Abtastwert"""
        if not self.gueltig:
            return t_ab
        if nur48:
            tn = t_ab + (B48_LAGE - (t_ab + self.e)) % RAHMEN
        else:
            tn = t_ab + (-(t_ab + self.e)) % SYM
        if self.t_wirk is not None and self.t_wirk <= tn:
            tn = max(self.t_wirk, t_ab)
        return tn

    def _nachziehen(self, t1):
        """rechnet die ausgelassenen Takte bis t1 ein (alter Versatz, kein Sprung): nur ann kann sich ändern"""
        if t1 <= self.tz:
            return
        p0 = self.p_tz
        p1 = (p0 + (t1 - self.tz)) % RAUM
        m = (p1 // SYM - p0 // SYM) % (RAUM // SYM)
        if m:
            dd0 = (p0 // SYM - self.ann) & 511
            for j in range(1, min(m, SYM_RAHMEN) + 1):
                if 0 < ((dd0 + j) & 511) < 256:   # an dieser Grenze fiel ein Puls; danach folgt ann jedem Symbol
                    self.ann = (p1 // SYM) & 511
                    break
        self.tz = t1
        self.p_tz = p1

    def tick(self, t):
        """Abtastwert t → (rx_sym_start, Lage)"""
        if not self.gueltig:
            if self.t_wirk is not None and t >= self.t_wirk:
                self.e = self.e_reg
                self.t_wirk = None
            p = (t + self.e) % RAUM
            feuer = p % SYM == 0
            self.ann = (p // SYM) & 511
            self.gueltig = True
        else:
            self._nachziehen(t - 1)
            erw = (self.p_tz + 1) % RAUM
            if self.t_wirk is not None and t >= self.t_wirk:
                self.e = self.e_reg
                self.t_wirk = None
            p = (t + self.e) % RAUM
            idx = (p // SYM) & 511
            ab = (p - erw) % RAUM
            if ab > 67 and ab < RAUM - 67:        # großer Sprung
                feuer = p % SYM == 0
                self.ann = idx
            else:
                feuer = 0 < ((idx - self.ann) & 511) < 256
                if feuer:
                    self.ann = idx
        self.tz = t
        self.p_tz = p
        return feuer, p


# ---------------------------------------------------------------------------------------------------- Ablauf
class Ablauf:
    """ng_slotctl an hnap_timebase. Stimuli: lauf, akq, ende, det, s1fehl, neu, rx_en, reg, ktx, abbruch (Kopf).
    Ausgänge sammeln sich in self.ereignisse (der Aufrufer leert die Liste selbst), Register in den Attributen.
    nur48 = True (für die Messung): gerechnet werden nur die Takte von (sf 0, sym 48), Sprungstellen und der erste
    Abtastwert – dieselben Zustandsübergänge, aber nur deren Symbolereignisse (Selbsttest 8)."""

    def __init__(self, rolle="ue", halt=VORGABE["halt"], fenster=VORGABE["fenster"], ra_vorw=VORGABE["ra_vorw"],
                 rx_en=1, rx_offset=0, ktx_n=0, ktx_dtheta=0, nur48=False):
        assert rolle in ("ue", "bs")
        self.ue = rolle == "ue"
        self.rolle = rolle
        self.nur48 = nur48
        self.zb = Zeitbasis(self.ue, rx_offset)
        self.halt, self.fenster, self.ra_vorw = halt & 31, fenster & 63, ra_vorw & 1
        self.ktx_n, self.ktx_dtheta = ktx_n & 15, ktx_dtheta & M32
        self.en = 0
        self.t = -1                               # laufender Abtastwert (−1: noch keiner)
        self._abbr = False                        # ng_abbruch kommt mit dem nächsten Takt
        self._sperr_t = None                      # Abtastwert, dessen rx_sym_start übergangen wird (E10)
        self.z = Z_RUHE
        self.synced = 0
        self.synced_once = 0
        self.frei = 0
        self.dt = 0
        self.dt_abgel = 0
        self.letzte = 0
        self.sync_t = 0
        self.sync_e = 0
        self.sync_cfo = 0
        self.sync_cfo_roh = 0
        self.b48 = 0
        self.soll = 0
        self.ra_rahmen = 0
        self.cur = None                           # (basis, rahmen, sf, sym) des letzten Symbolereignisses
        self.cur_v = False                        # Sperre gegen doppelte Symbolereignisse gilt
        self.cnt = [0] * 5                        # Pulse cnt_sy[0 … 4]
        self.n_akq = 0                            # ev_acq (CNT_SYNC)
        self.n_gewinn = 0
        self.n_verlust_ev = 0
        self.n_ra = 0
        self.n_epoche = 0
        self.n_sym = 0
        self.ereignisse = []
        self.rx_en(rx_en)

    # ------------------------------------------------------------------ Hilfen
    def _aus(self, *ev):
        self.ereignisse.append(ev)

    def _zaehl(self, i):
        self.cnt[i] += 1
        self._aus("zaehl", self.t, i)

    def _start_frei(self):
        """sy_start wie aus der Ruhe: start_n = rb_t_wr − 1 + 63, ohne Grenze, ohne Filter"""
        self._aus("start", self.t, (self.t + START_RUHE) & M32, 0, 0, 0, 0)
        self.z = Z_SUCHE

    def _ruhe(self):
        if not self.en or self.z != Z_RUHE:
            return
        if not self.ue:
            self.z = Z_LAEUFT
        elif self.t >= 0:                         # rb_t_wr ≠ 0
            self._start_frei()

    def _verlust(self):
        if self.synced:
            self.synced = 0
            self.n_verlust_ev += 1
            self._aus("verlust", self.t)
            self._zaehl(C_VERLUST)
        self.cur_v = False
        self._start_frei()

    def _verfehlt(self):
        self.frei = min(self.frei + 1, FREI_MAX)
        self._zaehl(C_FREI)
        if self.frei > self.halt:
            self._verlust()
        else:
            self.z = Z_FOLGT

    def _epoche(self, s, wirk):
        t48 = self.t & M48
        ep = (t48 + s32((s + 1) - (self.t & M32))) & M48
        self.n_epoche += 1
        self._aus("epoche", self.t, ep)
        self.zb.epoche(ep, t48, self.t + 1 if wirk is None else wirk)

    def _symbol(self, t, p):
        if not self.en or not (self.synced or not self.ue):
            return
        rahmen, sf, sym, smp = Zeitbasis.teile(p)
        if self.cur_v and self.cur[1:] == (rahmen, sf, sym):
            return                                # Sperre: dasselbe Symbol noch einmal
        basis = (t - smp) & M32
        self.cur = (basis, rahmen, sf, sym)
        self.cur_v = True
        self.n_sym += 1
        self._aus("sym", t, basis, rahmen, sf, sym)
        if sf == 0 and sym == SUCH_SYM:
            if self.z in (Z_FOLGT, Z_NEUSUCHE):
                self.b48 = basis
                self.soll = (basis + SOLL_ABSTAND) & M32
                prev = self.ktx_dtheta if self.ktx_n else self.sync_cfo
                self._aus("start", t, basis, 1, (basis + LIM_ABSTAND) & M32, 1, prev)
                self.z = Z_NEUSUCHE
            elif self.z in (Z_LAEUFT, Z_RASUCHE):
                self.b48 = basis
                self.ra_rahmen = rahmen
                self._aus("start", t, (basis + BS_START) & M32, 1, (basis + LIM_ABSTAND) & M32, 0, 0)
                self.z = Z_RASUCHE

    def _tick(self, t):
        feuer, p = self.zb.tick(t)
        self.t = t
        if self._abbr:                            # ng_abbruch in diesem Takt: kein Symbolereignis (E1)
            self._abbr = False
            if self.ue:
                if self.z != Z_RUHE:
                    self._verlust()
            elif self.z != Z_RUHE:
                if self.z == Z_RASUCHE:
                    self._aus("stop", t)
                self.z = Z_RUHE
                self.cur_v = False
        elif feuer and t != self._sperr_t:
            self._symbol(t, p)
        self._sperr_t = None
        self._ruhe()

    # ------------------------------------------------------------------ Stimuli
    def lauf(self, t_ziel, halt_bei=None):
        """rechnet alle Takte bis einschließlich t_ziel; mit halt_bei (Menge von Ereignisnamen) endet der Lauf nach
        dem ersten Takt, der ein solches Ereignis gab. → erreichte Zeit"""
        while True:
            tn = self.zb.naechster(self.t + 1, self.nur48)
            if tn > t_ziel:
                break
            n0 = len(self.ereignisse)
            self._tick(tn)
            if halt_bei is not None:
                for ev in self.ereignisse[n0:]:
                    if ev[0] in halt_bei:
                        return self.t
        if t_ziel > self.t:
            self.t = t_ziel
        return self.t

    def rx_en(self, v):
        v = 1 if v else 0
        if self.en and not v and self.z != Z_RUHE:
            if self.z in (Z_SUCHE, Z_NEUSUCHE, Z_RASUCHE):
                self._aus("stop", self.t)
            self.synced = 0
            self.cur_v = False
            self.z = Z_RUHE
        self.en = v
        self._ruhe()

    def reg(self, halt, fenster, ra_vorw):
        self.halt, self.fenster, self.ra_vorw = halt & 31, fenster & 63, ra_vorw & 1

    def ktx(self, n, dtheta):
        self.ktx_n, self.ktx_dtheta = n & 15, dtheta & M32

    def det(self):
        self._zaehl(C_DET)

    def s1fehl(self):
        self._zaehl(C_S1FEHL)

    def neu(self):
        if self.ue and self.z != Z_RUHE:
            self._verlust()

    def abbruch(self):
        self.zb.neustart()
        self.t = -1
        self._abbr = True
        self._sperr_t = None

    def ende(self):
        if self.z == Z_NEUSUCHE:
            self.letzte = L_KEINE
            self._verfehlt()
        elif self.z == Z_RASUCHE:
            self.letzte = L_KEINE
            self.z = Z_LAEUFT

    def akq(self, s, cfo, e, wirk=None):
        s &= M32
        cfo &= M32
        self.sync_cfo_roh = cfo
        if self.z == Z_SUCHE:
            self._epoche(s, wirk)
            self.sync_t, self.sync_e, self.sync_cfo = s, e, cfo
            self.synced = 1
            self.synced_once = 1
            self.frei = 0
            self.n_akq += 1
            self.n_gewinn += 1
            self._aus("akq", self.t)
            self._aus("gewinn", self.t)
            self._sperr_t = self.t + 1            # E10
            self.z = Z_FOLGT
        elif self.z == Z_NEUSUCHE:
            d = s32((s + 1) - self.soll)
            if -self.fenster <= d <= self.fenster:
                self._epoche(s, wirk)
                self.sync_t, self.sync_e, self.sync_cfo = s, e, cfo
                self.frei = 0
                self.dt = d
                self.letzte = L_ANGENOMMEN
                self.n_akq += 1
                self._aus("akq", self.t)
                self.z = Z_FOLGT
            else:
                self.dt_abgel = sat8(d)
                self._zaehl(C_ABGEL)
                self.letzte = L_VERWORFEN
                self._verfehlt()
        elif self.z == Z_RASUCHE:
            self.sync_t, self.sync_e, self.sync_cfo = s, e, cfo
            self.n_akq += 1
            self._aus("akq", self.t)
            rt = s32(s - self.b48) - RT_OFF
            if RT_MIN <= rt <= RT_MAX:
                self.n_ra += 1
                self._aus("ra", self.t, (s + 1) & M32, self.ra_rahmen, rt, cfo)
                self.dt = rt
                self.letzte = L_ANGENOMMEN
            else:
                self._zaehl(C_ABGEL)
                self.dt_abgel = sat8(rt)
                self.letzte = L_VERWORFEN
            self.z = Z_LAEUFT

    # ------------------------------------------------------------------ Register
    def sync_st(self):
        return (self.letzte << 24) | ((self.dt_abgel & 0xFF) << 16) | ((self.dt & 0xFF) << 8) | (self.z << 5) | self.frei

    def zustand(self):
        return dict(t=self.t, zustand=self.z, synced=self.synced, synced_once=self.synced_once, frei=self.frei,
                    dt=self.dt, dt_abgel=self.dt_abgel, letzte=self.letzte, sync_st=self.sync_st(), sync_t=self.sync_t,
                    sync_e=self.sync_e, sync_cfo=self.sync_cfo, sync_cfo_roh=self.sync_cfo_roh, n_akq=self.n_akq,
                    n_frei=self.cnt[C_FREI], n_abgel=self.cnt[C_ABGEL], n_verlust=self.cnt[C_VERLUST],
                    n_det=self.cnt[C_DET], n_s1fehl=self.cnt[C_S1FEHL], b48=self.b48, soll=self.soll)


# ---------------------------------------------------------------------------------------------------- Vektoren
KOPF_FELDER = ("rolle", "rx_en", "halt", "fenster", "ra_vorw", "rx_offset", "ktx_n", "ktx_dtheta")
KOPF_VORGABE = dict(rolle="ue", rx_en=1, halt=VORGABE["halt"], fenster=VORGABE["fenster"], ra_vorw=VORGABE["ra_vorw"],
                    rx_offset=0, ktx_n=0, ktx_dtheta=0)
OPS = {"lauf": 0, "akq": 4, "ende": 0, "det": 0, "s1fehl": 0, "neu": 0, "rx_en": 1, "reg": 3, "ktx": 2, "abbruch": 0}
HEX_FELD = {"akq": (1, 2), "ktx": (1,)}           # Stellen (hinter t), die hexadezimal geschrieben werden


def wende_an(m, op, t, a=()):
    """ein Stimulus (op, t, Felder) auf das Modell m"""
    m.lauf(t)
    if op == "akq":
        m.akq(a[0], a[1], a[2], a[3] if len(a) > 3 else None)
    elif op == "ende":
        m.ende()
    elif op == "det":
        m.det()
    elif op == "s1fehl":
        m.s1fehl()
    elif op == "neu":
        m.neu()
    elif op == "rx_en":
        m.rx_en(a[0])
    elif op == "reg":
        m.reg(a[0], a[1], a[2])
    elif op == "ktx":
        m.ktx(a[0], a[1])
    elif op == "abbruch":
        m.abbruch()
    elif op != "lauf":
        raise ValueError("unbekannter Stimulus %r" % (op,))


def stim_zeile(op, t, a=()):
    f = [op, str(t)]
    for i, x in enumerate(a):
        f.append("0x%x" % x if i in HEX_FELD.get(op, ()) else str(x))
    return " ".join(f)


def kopf_zeile(kopf):
    k = dict(KOPF_VORGABE)
    k.update(kopf)
    return "kopf " + " ".join("%s=%s" % (n, "0x%x" % k[n] if n == "ktx_dtheta" else k[n]) for n in KOPF_FELDER)


def lies_stimulus(pfad):
    """stim.txt → (kopf, [(op, t, (Felder …))])"""
    kopf = dict(KOPF_VORGABE)
    schritte = []
    with open(pfad) as f:
        for nr, zeile in enumerate(f, 1):
            w = zeile.split("#")[0].split()
            if not w:
                continue
            if w[0] == "kopf":
                for teil in w[1:]:
                    n, v = teil.split("=")
                    if n not in KOPF_FELDER:
                        raise ValueError("%s:%d: unbekanntes Kopffeld %s" % (pfad, nr, n))
                    kopf[n] = v if n == "rolle" else int(v, 0)
                continue
            if w[0] not in OPS or len(w) != 2 + OPS[w[0]]:
                raise ValueError("%s:%d: %r" % (pfad, nr, zeile.strip()))
            schritte.append((w[0], int(w[1], 0), tuple(int(x, 0) for x in w[2:])))
    return kopf, schritte


def ereignis_zeile(ev):
    n = ev[0]
    if n == "start":
        return "start %d %d %d %d %d 0x%08x" % ev[1:]
    if n == "ra":
        return "ra %d %d %d %d 0x%08x" % ev[1:]
    return " ".join(str(x) for x in ev)


def zst_zeile(nr, m):
    z = m.zustand()
    return "zst %d %d %d %d %d %d %d %d %d 0x%07x %d 0x%010x 0x%08x 0x%08x %d %d %d %d %d %d" % (
        nr, z["t"], z["zustand"], z["synced"], z["synced_once"], z["frei"], z["dt"], z["dt_abgel"], z["letzte"],
        z["sync_st"], z["sync_t"], z["sync_e"], z["sync_cfo"], z["sync_cfo_roh"], z["n_akq"], z["n_frei"],
        z["n_abgel"], z["n_verlust"], z["n_det"], z["n_s1fehl"])


def spiele(kopf, schritte):
    """Stimulus → (Sollzeilen, Zahl der Ereignisse)"""
    k = dict(KOPF_VORGABE)
    k.update(kopf)
    m = Ablauf(**k)
    aus = []
    n_ev = 0
    for nr, (op, t, a) in enumerate(schritte):
        wende_an(m, op, t, a)
        n_ev += len(m.ereignisse)
        aus.extend(ereignis_zeile(ev) for ev in m.ereignisse)
        del m.ereignisse[:]
        aus.append(zst_zeile(nr, m))
    return aus, n_ev


class _Bau:
    """baut einen Fall am laufenden Modell: die Zahlen des Stimulus folgen dem Raster, das das Modell selbst führt"""

    def __init__(self, name, inhalt, **kopf):
        self.name, self.inhalt = name, inhalt
        self.kopf = dict(KOPF_VORGABE)
        self.kopf.update(kopf)
        self.m = Ablauf(**self.kopf)
        self.schritte = []

    def tu(self, op, t, *a):
        self.schritte.append((op, t, tuple(a)))
        wende_an(self.m, op, t, a)
        del self.m.ereignisse[:]
        return self

    def akq(self, s, verzug=5, cfo=0x00123456, e=0x12345678, wirk=None):
        """sy_acq mit Index s, gemeldet verzug Abtastwerte später; wirk = Meldung + 1, wenn nicht genannt"""
        t = s + verzug
        return self.tu("akq", t, s, cfo, e, t + 1 if wirk is None else wirk)

    def bis48(self, nach=4):
        """lässt das Modell bis zum nächsten Suchbeginn (sf 0, sym 48) laufen, Zustandszeile nach Abtastwerte später;
        → b48"""
        m = self.m
        m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
        del m.ereignisse[:]
        assert m.z in (Z_NEUSUCHE, Z_RASUCHE), "kein Suchbeginn in zwei Rahmen (%s)" % self.name
        self.tu("lauf", m.t + nach)
        return m.b48

    def ende(self, nach=1040):
        """Suche endet ohne Akquisition, gemeldet nach Abtastwerte hinter b48 (letzte SEEK-Auswertung b48 + 1024)"""
        return self.tu("ende", self.m.b48 + nach)


def faelle():
    """Prüffälle für ng/tb/slotctl → Liste von _Bau (name, inhalt, kopf, schritte)"""
    aus = []
    cfo = 0xFFFE0000

    # ---- UE: Rechenbeispiel der Naht §15 Nr. 7, angenommen
    b = _Bau("ue_naht15_angenommen", "erster Fang, Neusuche mit b48 = 100 000, s = 100 952: d = +1 angenommen")
    b.tu("lauf", 0)
    b.akq(66135, cfo=0x00010000)                  # Epoche 66 136 → nächstes (sf 0, sym 48) bei 100 000
    b.tu("lauf", 66136 + 3 * SYM)
    b48 = b.bis48()
    assert b48 == 100000
    b.akq(100952, cfo=0x00020000)
    b.tu("lauf", b.m.t + 3 * SYM)
    b48 = b.bis48()                               # 100 953 − 952 + 34 816 = 134 817
    b.akq(b48 + 951, cfo=0x00030000)              # d = 0
    b.tu("lauf", b.m.t + 2 * SYM)
    aus.append(b)

    # ---- UE: Rechenbeispiel der Naht §15 Nr. 7, verworfen
    b = _Bau("ue_naht15_verworfen", "Neusuche mit b48 = 100 000, s = 100 990: d = +39 verworfen, frei + 1")
    b.tu("lauf", 0)
    b.akq(66135)
    b48 = b.bis48()
    assert b48 == 100000
    b.akq(100990, cfo=0x00777777)
    b.tu("lauf", b.m.t + 2 * SYM)
    b48 = b.bis48()                               # Epoche unverändert: 134 816
    b.akq(b48 + 951)                              # angenommen, frei wieder 0
    b.tu("lauf", b.m.t + SYM)
    aus.append(b)

    # ---- UE: Annahmefenster an beiden Rändern
    b = _Bau("ue_fenster", "fenster 4: d = −4, +4 angenommen, −5, +5 verworfen; fenster 0: nur d = 0; dt_abgel gesättigt")
    b.tu("lauf", 0)
    b.akq(40000)
    for d in (-4, 4, -5, 5):
        b48 = b.bis48()
        b.akq(b48 + 951 + d)
        b.tu("lauf", b.m.t + SYM)
    b48 = b.bis48()
    b.tu("reg", b.m.t, 16, 0, 1)
    b.akq(b48 + 951 + 1)                          # fenster 0: d = +1 verworfen
    b48 = b.bis48()
    b.akq(b48 + 951)                              # d = 0 angenommen
    b48 = b.bis48()
    b.akq(b48 + 951 + 131, verzug=6)              # d = +131 → dt_abgel = 127
    b48 = b.bis48()
    b.akq(b48 + 2)                                # d = −949 → dt_abgel = −128
    b.tu("lauf", b.m.t + SYM)
    aus.append(b)

    # ---- UE: Freilauf bis halt, dann wieder Fang
    b = _Bau("ue_freilauf", "halt 3: drei Rahmen ohne Akquisition im Freilauf (frei 1, 2, 3), dann angenommen", halt=3)
    b.tu("lauf", 0)
    b.akq(50000)
    for _ in range(3):
        b.bis48()
        b.tu("det", b.m.b48 + 400)
        b.tu("s1fehl", b.m.b48 + 930)
        b.ende()
    b48 = b.bis48()
    b.akq(b48 + 950)                              # d = −1 nach drei Rahmen Freilauf
    b.tu("lauf", b.m.t + 3 * SYM)
    b.bis48()
    b.ende()
    aus.append(b)

    # ---- UE: Verlust und Wiederfinden
    b = _Bau("ue_verlust", "halt 2: dritter verfehlter Rahmen → Verlust, freie Suche, Wiederfinden an anderer Lage",
             halt=2)
    b.tu("lauf", 0)
    b.akq(30000)
    for _ in range(3):
        b.bis48()
        b.ende()
    assert b.m.z == Z_SUCHE and not b.m.synced
    t = b.m.t
    b.tu("lauf", t + 5000)                        # keine Symbolereignisse ohne Synchronisation
    b.akq(t + 20000, cfo=0x00444444)              # Wiederfinden: neues Raster
    b.tu("lauf", b.m.t + 4 * SYM)
    b48 = b.bis48()
    b.akq(b48 + 951)
    b.tu("lauf", b.m.t + SYM)
    aus.append(b)

    # ---- UE: halt 0 wie heute, halt 31 hält immer
    b = _Bau("ue_halt0", "halt 0: Verlust beim ersten verfehlten Rahmen; verworfene Akquisition gibt ebenfalls Verlust",
             halt=0)
    b.tu("lauf", 0)
    b.akq(20000)
    b.bis48()
    b.ende()
    t = b.m.t
    b.akq(t + 9000)
    b48 = b.bis48()
    b.akq(b48 + 951 + 9)                          # verworfen → Verlust
    b.tu("lauf", b.m.t + 300)
    aus.append(b)

    # ---- UE: erzwungene Neusuche in den Zuständen 1, 2, 3
    b = _Bau("ue_neu", "NG_SYNC.neu in Zustand 1 (nur neuer Start), 2 und 3 (Verlust)")
    b.tu("lauf", 0)
    b.tu("neu", 500)                              # Zustand 1
    b.akq(20000)
    b.tu("neu", b.m.t + 3000)                     # Zustand 2
    b.akq(b.m.t + 10000)
    b48 = b.bis48()
    b.tu("neu", b48 + 300)                        # Zustand 3
    b.akq(b48 + 951, verzug=7)                    # derselbe Rahmen, jetzt als erster Fang
    b.tu("lauf", b.m.t + 3 * SYM)
    aus.append(b)

    # ---- UE: rx_en
    b = _Bau("ue_rx_en", "rx_en = 0 in Zustand 3 (sy_stop), 2 (kein sy_stop), 1 (sy_stop); Start aus der Ruhe mit t + 63",
             rx_en=0)
    b.tu("lauf", 1000)
    b.tu("rx_en", 1000, 1)                        # start 1063
    b.akq(20000)
    b48 = b.bis48()
    b.tu("rx_en", b48 + 200, 0)
    b.tu("lauf", b48 + 5000)
    b.tu("rx_en", b48 + 5000, 1)
    b.akq(b48 + 30000)
    b.tu("rx_en", b.m.t + 2000, 0)
    b.tu("rx_en", b.m.t + 10, 1)
    b.tu("rx_en", b.m.t + 500, 0)
    b.tu("lauf", b.m.t + 200)
    aus.append(b)

    # ---- UE: Abbruch des Abtaststroms
    b = _Bau("ue_abbruch", "ng_abbruch in Zustand 2: Verlust, Suche ab 63 der neuen Zählung, neuer Fang")
    b.tu("lauf", 0)
    b.akq(20000)
    b.tu("abbruch", b.m.t + 7000)
    b.tu("lauf", 0)
    b.tu("lauf", 200)
    b.akq(15000)
    b.tu("lauf", b.m.t + 3 * SYM)
    b48 = b.bis48()
    b.akq(b48 + 951)
    aus.append(b)

    # ---- UE: Epochenbefehl vor und nach dem Beginn von SF0/62
    b = _Bau("ue_epoche_sf62", "d = −4 wirkt vor dem alten SF0/62 (Ereignis mitten im Symbol), d = −3 danach, d = +3")
    b.tu("lauf", 0)
    b.akq(25000)
    b48 = b.bis48()
    b.akq(b48 + 951 - 4, verzug=1)                # s + 1 = soll − 4, gemeldet bei soll − 4, wirkt ab soll − 3
    b.tu("lauf", b.m.t + 3 * SYM)
    b48 = b.bis48()
    b.akq(b48 + 951 - 3, verzug=9)                # wirkt ab soll + 7: SF0/62 behält die alte Basis
    b.tu("lauf", b.m.t + 3 * SYM)
    b48 = b.bis48()
    b.akq(b48 + 951 + 3, verzug=4)
    b.tu("lauf", b.m.t + 3 * SYM)
    aus.append(b)

    # ---- UE: Vorwert des CFO-Filters
    b = _Bau("ue_ktx", "sy_cfo_prev = sync_cfo bei ktx_n = 0, sonst ktx_dtheta")
    b.tu("lauf", 0)
    b.akq(20000, cfo=0x0BADF00D)
    b.bis48()
    b.ende()
    b.tu("ktx", b.m.t + 100, 3, 0xCAFE0001)
    b.bis48()
    b.ende()
    b.tu("ktx", b.m.t + 100, 0, 0xCAFE0002)
    b.bis48()
    b.ende()
    aus.append(b)

    # ---- UE: Suchfenster ohne Meldung von hnap_sync (E3)
    b = _Bau("ue_ohne_ende", "Neusuche ohne akq und ohne ende: das nächste (sf 0, sym 48) startet neu, kein Zähler (E3)")
    b.tu("lauf", 0)
    b.akq(22000)
    b.bis48()
    b.bis48()
    b48 = b.bis48()
    b.akq(b48 + 951)
    b.tu("lauf", b.m.t + SYM)
    aus.append(b)

    # ---- BS: Rechenbeispiel der Naht §15 Nr. 7
    b = _Bau("bs_naht15", "b48 = 200 000: s = 200 353 → rach_timing 14, ra_n0 200 354; s = 200 500 → 161, verworfen; "
             "davor fünf RA-Fenster ohne Meldung von hnap_sync (E3)", rolle="bs", rx_offset=20344)
    b.tu("lauf", 199000)
    b48 = b.bis48()
    assert b48 == 200000
    b.akq(200353, cfo=0x00005555)
    b.tu("lauf", b.m.t + 2 * SYM)
    b48 = b.bis48()
    b.akq(b48 + 500, cfo=0x00006666)
    b.tu("lauf", b.m.t + SYM)
    b.bis48()
    b.ende(nach=1100)
    aus.append(b)

    # ---- BS: Ränder des Bereichs
    b = _Bau("bs_bereich", "rach_timing −16, −17, 64, 65 (zwei mit, zwei ohne Auftrag); dt_abgel gesättigt", rolle="bs")
    b.tu("lauf", 0)
    for rt in (-16, -17, 64, 65, 400, -200):
        b48 = b.bis48()
        b.tu("det", b48 + 100)                    # vor jeder Meldung (rt = −200: s + 5 = b48 + 144), Zeiten aufsteigend
        b.akq(b48 + RT_OFF + rt)
        b.tu("lauf", b.m.t + SYM)
    aus.append(b)

    # ---- BS: rx_en und Abbruch
    b = _Bau("bs_rx_en", "rx_en = 0 in Zustand 5 (sy_stop) und 4; ng_abbruch in Zustand 5", rolle="bs", rx_en=0)
    b.tu("lauf", 3000)
    b.tu("rx_en", 3000, 1)
    b48 = b.bis48()
    b.tu("rx_en", b48 + 100, 0)
    b.tu("lauf", b48 + 2000)
    b.tu("rx_en", b48 + 2000, 1)
    b.tu("rx_en", b48 + 2500, 0)                  # Zustand 4: kein sy_stop
    b.tu("rx_en", b48 + 2600, 1)
    b48 = b.bis48()
    b.tu("abbruch", b48 + 300)
    b.tu("lauf", 0)
    b.tu("lauf", 500)
    b48 = b.bis48()
    b.akq(b48 + RT_OFF + 20)
    aus.append(b)
    return aus


def schreibe_vektoren(ordner):
    os.makedirs(ordner, exist_ok=True)
    zeilen = []
    for b in faelle():
        o = os.path.join(ordner, b.name)
        os.makedirs(o, exist_ok=True)
        with open(os.path.join(o, "stim.txt"), "w") as f:
            f.write("# %s – %s\n# erzeugt von ng/sim/sync_ablauf.py --vektoren; Format im Kopf des Programms\n" % (
                b.name, b.inhalt))
            f.write(kopf_zeile(b.kopf) + "\n")
            f.write("".join(stim_zeile(op, t, a) + "\n" for op, t, a in b.schritte))
        soll, n_ev = spiele(b.kopf, b.schritte)
        with open(os.path.join(o, "soll.txt"), "w") as f:
            f.write("# %s – Soll zu stim.txt\n" % b.name)
            f.write("\n".join(soll) + "\n")
        zeilen.append("%s rolle %s schritte %d ereignisse %d – %s" % (b.name, b.kopf["rolle"], len(b.schritte), n_ev,
                                                                    b.inhalt))
    with open(os.path.join(ordner, "faelle.txt"), "w") as f:
        f.write("\n".join(zeilen) + "\n")
    return len(zeilen)


# ---------------------------------------------------------------------------------------------------- Selbsttest
class _Wortgetreu:
    """Empfangszeitlinie des UE Wort für Wort nach hnap_timebase.v (madd, minc, mnear, Epochenumrechnung mit Quotient
    und Rest, rx_ann) – jeder Abtastwert einzeln; nur für den Selbsttest gegen die lineare Fassung in Zeitbasis"""

    def __init__(self):
        self.e = (0, 0)                           # e_r: (Symbolzahl 25 bit, smp)
        self.e_wirk = (0, 0)
        self.t_wirk = None
        self.m = None                             # m_r
        self.cur = None                           # {rx_frame, rx_sf, rx_sym, rx_smp}
        self.ann = 0

    @staticmethod
    def madd(a, b):
        rs = a[1] + b[1]
        c = 1 if rs >= SYM else 0
        return ((a[0] + b[0] + c) & 0x1FFFFFF, rs - SYM if c else rs)

    @staticmethod
    def minc(a):
        return ((a[0] + 1) & 0x1FFFFFF, 0) if a[1] == SYM - 1 else (a[0], a[1] + 1)

    @staticmethod
    def mnear(a, b):
        d = (b[0] - a[0]) & 0x1FFFFFF
        return d == 0 or (d == 1 and b[1] < a[1]) or (d == 0x1FFFFFF and b[1] > a[1])

    def epoche(self, epoch_t, t_jetzt, t_wirk):
        diff = t_jetzt - epoch_t                  # ep_diff, |diff| < 65 536
        q_s, rem = diff // SYM, diff % SYM
        ep_m = (t_jetzt // SYM, t_jetzt % SYM)    # m_r im Abtastwert t_jetzt
        ep_rd = rem - ep_m[1]
        bor = 1 if ep_rd < 0 else 0
        ep_rr = ep_rd + SYM if bor else ep_rd
        ep_q = (62 + q_s - (ep_m[0] & 511) - bor) & 511
        dq = ep_q - (self.e[0] & 511)
        f = (self.e[0] >> 9) + (-1 if dq > 256 else (1 if dq < -256 else 0))
        self.e = (((f & 0xFFFF) << 9) | ep_q, ep_rr)
        self.t_wirk = t_wirk

    def tick(self, t):
        if self.t_wirk is not None and t >= self.t_wirk:
            self.e_wirk = self.e
            self.t_wirk = None
        self.m = (0, 0) if self.m is None else self.minc(self.m)
        rx = self.madd(self.m, self.e_wirk)
        idx = rx[0] & 511
        if self.cur is None:
            feuer = rx[1] == 0
            self.ann = idx
        else:
            erw = self.minc(self.cur)
            if rx != erw and not self.mnear(erw, rx):
                feuer = rx[1] == 0
                self.ann = idx
            else:
                d = (idx - self.ann) & 511
                feuer = d != 0 and d < 256
                if feuer:
                    self.ann = idx
        self.cur = rx
        return feuer, (rx[0] >> 9, (rx[0] >> 6) & 7, rx[0] & 63, rx[1])


class _Zufall:
    """kleiner fester Zufallsgenerator (LCG), damit der Selbsttest nicht von der Python-Fassung abhängt"""

    def __init__(self, saat):
        self.x = saat & M32

    def zahl(self, n):
        self.x = (self.x * 1664525 + 1013904223) & M32
        return (self.x >> 8) % n


def _zufallslauf(saat, rolle, nur48, n_rahmen=60):
    """zufälliger Stimulus über n_rahmen Suchfenster → (Zustandsfolge, Ereignisse ohne sym)"""
    z = _Zufall(saat)
    m = Ablauf(rolle=rolle, halt=z.zahl(6), fenster=z.zahl(6), rx_offset=z.zahl(300) - 150, nur48=nur48)
    spur = []
    andere = []
    m.lauf(0)
    for _ in range(n_rahmen):
        if m.z == Z_SUCHE:
            w = z.zahl(10)
            if w < 7:
                t = m.t + 1 + z.zahl(3 * RAHMEN)
                m.lauf(t)
                m.akq(t - 5 - z.zahl(4), z.zahl(1 << 20), z.zahl(1 << 30), t + 1 + z.zahl(2))
            elif w == 7:
                m.lauf(m.t + 1 + z.zahl(5000))
                m.neu()
            else:
                m.lauf(m.t + 1 + z.zahl(RAHMEN))
        else:
            m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
            if m.z not in (Z_NEUSUCHE, Z_RASUCHE):
                break
            b48 = m.b48
            w = z.zahl(12)
            if w < 6:
                d = z.zahl(15) - 7
                s = (b48 + 951 + d) if m.ue else (b48 + RT_OFF + z.zahl(120) - 30)
                t = s + 1 + z.zahl(12)
                m.lauf(t)
                m.akq(s, z.zahl(1 << 20), z.zahl(1 << 30), t + 1 + z.zahl(2))
            elif w < 10:
                m.lauf(b48 + 1030 + z.zahl(80))
                m.ende()
            elif w == 10:
                m.lauf(b48 + 100 + z.zahl(900))
                m.neu()
            else:
                m.lauf(b48 + 100 + z.zahl(900))
                m.rx_en(0)
                m.lauf(m.t + z.zahl(3000))
                m.rx_en(1)
        spur.append(tuple(sorted(m.zustand().items())))
        andere.extend(ev for ev in m.ereignisse if ev[0] != "sym")
        del m.ereignisse[:]
    return spur, andere


def selbsttest():
    zaehler = [0, 0]

    def melde(name, gut, text=""):
        zaehler[0] += 1
        zaehler[1] += 0 if gut else 1
        print("  %-4s %s %s" % ("gut" if gut else "FEHL", name, text))

    def ev(m, name):
        return [e for e in m.ereignisse if e[0] == name]

    print("1  Zeitlinie: lineare Fassung gegen die Nachbildung von hnap_timebase Wort für Wort, jeder Abtastwert")
    gut, gut_aus, gut_48, n_p, n_gross, n_klein, n_mitte = True, True, True, 0, 0, 0, 0
    N = 100000
    for saat in range(5):
        z = _Zufall(1000 + saat)
        a, w = Zeitbasis(True), _Wortgetreu()
        befehle, pulse = [], []
        t_bef = 2000 + z.zahl(3000)
        for t in range(N):
            fa, pa = a.tick(t)
            fw, pw = w.tick(t)
            gut &= fa == fw and Zeitbasis.teile(pa) == pw
            if fa:
                pulse.append((t, pa))
                n_mitte += pa % SYM != 0
            if t == t_bef:
                if z.zahl(4) == 0:                # großer Sprung an eine beliebige Stelle
                    ep = t - z.zahl(60000)
                    n_gross += 1
                else:                             # kleiner Sprung: Epoche um −9 … +9 neben dem letzten SF0/62
                    ep = t - (a.lage(t) - EPOCHE_LAGE) % RAHMEN + z.zahl(19) - 9
                    n_klein += 1
                tw = t + 1 + z.zahl(3)
                a.epoche(ep, t, tw)
                w.epoche(ep, t, tw)
                befehle.append((t, ep, tw))
                t_bef = t + 1 + z.zahl(7000)
                if z.zahl(2):                     # Befehl dicht an eine Symbolgrenze des laufenden Rasters legen
                    t_bef += (-a.lage(t_bef)) % SYM + z.zahl(17) - 8
        n_p += len(pulse)
        for nur48 in (False, True):               # dieselben Befehle, aber nur die nötigen Takte gerechnet
            c = Zeitbasis(True)
            pulse_c, tc, bi = [], 0, 0
            while True:
                grenze = befehle[bi][0] if bi < len(befehle) else N - 1
                tn = c.naechster(tc, nur48)
                if tn <= grenze:
                    fc, pc = c.tick(tn)
                    if fc:
                        pulse_c.append((tn, pc))
                    tc = tn + 1
                elif bi < len(befehle):
                    c.epoche(befehle[bi][1], befehle[bi][0], befehle[bi][2])
                    tc = max(tc, grenze + 1)
                    bi += 1
                else:
                    break
            if nur48:
                p48 = [x for x in pulse if (x[1] % RAHMEN) // SYM == SUCH_SYM]
                gut_48 &= set(pulse_c) <= set(pulse) and set(p48) <= set(pulse_c)
            else:
                gut_aus &= pulse_c == pulse
    melde("5 Läufe zu 100 000 Abtastwerten mit Epochenbefehlen: rx_sym_start und (Rahmen, sf, sym, smp) gleich",
          gut and n_mitte > 0, "(%d Pulse, %d davon mitten im Symbol, %d kleine und %d große Sprünge)" % (
              n_p, n_mitte, n_klein, n_gross))
    melde("Auslassen der Takte ohne Besonderheit (naechster, _nachziehen): dieselben Pulse", gut_aus)
    melde("nur48: jeder Puls von (sf 0, sym 48) kommt, kein Puls zu viel", gut_48)
    bs = Zeitbasis(False, 20344)
    melde("BS: Lage(t) = t − 2312 − RX_OFFSET_SMP; (sf 0, sym 48) bei t = 200 000 mit RX_OFFSET_SMP = 20 344",
          Zeitbasis.teile(bs.lage(200000))[1:] == (0, 48, 0) and Zeitbasis.teile(Zeitbasis(False).lage(2312)) == (0, 0, 0, 0))

    print("2  UE: Rechenbeispiele der Naht §15 Nr. 7 (b48 = 100 000)")
    m = Ablauf()
    m.lauf(0)
    melde("Ruhe → Suche mit dem ersten Abtastwert: sy_start_n = 63, ohne Grenze, ohne Filter",
          m.ereignisse == [("start", 0, 63, 0, 0, 0, 0)] and m.z == Z_SUCHE)
    del m.ereignisse[:]
    m.lauf(66140)
    melde("Suche: keine Symbolereignisse ohne Synchronisation", m.ereignisse == [])
    m.akq(66135, 0x1111, 0x2222)
    melde("erster Fang s = 66 135: Epochenbefehl 66 136, ev_acq, ev_gain, synced, Zustand 2",
          m.ereignisse == [("epoche", 66140, 66136), ("akq", 66140), ("gewinn", 66140)] and m.z == Z_FOLGT
          and m.synced == 1 and m.synced_once == 1 and (m.sync_t, m.sync_cfo, m.sync_e) == (66135, 0x1111, 0x2222))
    del m.ereignisse[:]
    m.lauf(100003)
    sy = ev(m, "sym")
    st = ev(m, "start")
    melde("erstes Symbolereignis SF0/63 bei s + 69, danach alle 68 Abtastwerte bis SF0/48 bei 100 000",
          sy[0][1:3] == (66204, 66204) and sy[0][4:] == (0, 63) and sy[-1][1:3] == (100000, 100000)
          and sy[-1][4:] == (0, 48) and len(sy) == 498
          and all(b[1] - a[1] == SYM for a, b in zip(sy, sy[1:])) and sy[-1][3] == sy[0][3] + 1)
    melde("Neusuche: sy_start_n = 100 000, sy_lim_n = 101 087, Filter mit sync_cfo, Soll-Epoche 100 952, Zustand 3",
          st == [("start", 100000, 100000, 1, 101087, 1, 0x1111)] and m.soll == 100952 and m.z == Z_NEUSUCHE)
    del m.ereignisse[:]
    m2 = Ablauf()                                 # Zwilling für das zweite Beispiel
    m2.lauf(66140)
    m2.akq(66135, 0x1111, 0x2222)
    m2.lauf(100003)
    del m2.ereignisse[:]
    m.lauf(100957)
    del m.ereignisse[:]
    m.akq(100952, 0x3333, 0x4444)
    melde("s = 100 952: d = +1 angenommen, epoch_t = 100 953, dt = 1, letzte = 1, frei = 0, Zustand 2",
          m.ereignisse == [("epoche", 100957, 100953), ("akq", 100957)] and m.dt == 1 and m.letzte == 1
          and m.frei == 0 and m.z == Z_FOLGT and m.sync_cfo == 0x3333 and m.sync_cfo_roh == 0x3333
          and m.sync_st() == (1 << 24) | (1 << 8) | (2 << 5))
    del m.ereignisse[:]
    m.lauf(101200)
    sy = ev(m, "sym")
    melde("SF0/62 um d = 1 länger: SF0/63 bei 101 021, SF1/0 bei 101 089 (kein Ereignis doppelt, keines fehlt)",
          [e[1:] for e in sy] == [(101021, 101021, sy[0][3], 0, 63), (101089, 101089, sy[0][3], 1, 0),
                                  (101157, 101157, sy[0][3], 1, 1)])
    m2.lauf(100995)
    del m2.ereignisse[:]
    m2.akq(100990, 0x5555, 0x6666)
    melde("s = 100 990: d = +39 verworfen: kein Epochenbefehl, dt_abgel = 39, cnt_sy[1] und [0], frei = 1, Zustand 2",
          m2.ereignisse == [("zaehl", 100995, 1), ("zaehl", 100995, 0)] and m2.dt_abgel == 39 and m2.letzte == 2
          and m2.frei == 1 and m2.z == Z_FOLGT and m2.synced == 1 and m2.sync_cfo == 0x1111
          and m2.sync_cfo_roh == 0x5555 and m2.sync_t == 66135)
    del m2.ereignisse[:]
    m2.lauf(134816 + 3)
    st = ev(m2, "start")
    melde("Freilauf: nächste Neusuche mit unveränderter Epoche bei b48 = 134 816", len(st) == 1 and st[0][2] == 134816)

    print("3  UE: Freilauf, Verlust, Wiederfinden")
    m = Ablauf(halt=16)
    m.lauf(30005)
    m.akq(30000, 1, 2)
    folge = []
    for i in range(17):
        m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
        b48 = m.b48
        m.lauf(b48 + 1040)
        del m.ereignisse[:]
        m.ende()
        folge.append((m.frei, m.synced, m.z, m.letzte, tuple(e[0] for e in m.ereignisse), b48))
    melde("halt 16: 16 verfehlte Rahmen im Freilauf (frei 1 … 16, synced, Zustand 2, letzte = 4, je cnt_sy[0])",
          all(f[:5] == (i + 1, 1, Z_FOLGT, 4, ("zaehl",)) for i, f in enumerate(folge[:16])))
    melde("Raster im Freilauf unverändert: b48 je Rahmen + 34 816",
          all(b[5] - a[5] == RAHMEN for a, b in zip(folge, folge[1:])))
    melde("17. verfehlter Rahmen: Verlust (ev_loss, cnt_sy[0] und [2], sy_start frei mit t + 63, Zustand 1, frei = 17)",
          folge[16][:4] == (17, 0, Z_SUCHE, 4) and m.ereignisse == [
              ("zaehl", m.t, 0), ("verlust", m.t), ("zaehl", m.t, 2), ("start", m.t, m.t + 63, 0, 0, 0, 0)]
          and m.cnt == [17, 0, 1, 0, 0])
    del m.ereignisse[:]
    t0 = m.t
    m.lauf(t0 + 50000)
    melde("nach dem Verlust ruhen die Symbolereignisse", m.ereignisse == [])
    m.akq(t0 + 49990, 7, 8)
    melde("Wiederfinden: Epochenbefehl, ev_acq, ev_gain, frei = 0, Zustand 2; synced_once bleibt",
          [e[0] for e in m.ereignisse] == ["epoche", "akq", "gewinn"] and m.frei == 0 and m.z == Z_FOLGT
          and m.synced == 1 and m.n_gewinn == 2 and m.n_akq == 2)
    m = Ablauf(halt=0)
    m.lauf(30005)
    m.akq(30000, 1, 2)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    m.lauf(m.b48 + 1040)
    m.ende()
    melde("halt 0: Verlust beim ersten verfehlten Rahmen (wie der Stand C2)", m.z == Z_SUCHE and m.synced == 0
          and m.cnt[:3] == [1, 0, 1])
    m = Ablauf(halt=31)
    m.lauf(30005)
    m.akq(30000, 1, 2)
    for i in range(40):
        m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
        m.lauf(m.b48 + 1040)
        m.ende()
    melde("halt 31: frei hält bei 31, kein Verlust nach 40 verfehlten Rahmen (E8)", m.frei == 31 and m.synced == 1
          and m.cnt[:3] == [40, 0, 0])
    m = Ablauf(halt=2, fenster=4)
    m.lauf(30005)
    m.akq(30000, 1, 2)
    gut = True
    for d, an in ((-4, 1), (4, 1), (-5, 0), (5, 0), (0, 1)):
        m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
        s = m.b48 + 951 + d
        m.lauf(s + 6)
        f0 = m.frei
        m.akq(s, 1, 2)
        gut &= (m.letzte == (1 if an else 2)) and (m.dt == d if an else m.dt_abgel == d) and m.frei == (0 if an else f0 + 1)
    melde("fenster 4: d = −4, +4, 0 angenommen (frei ← 0), −5, +5 verworfen (frei + 1)", gut and m.cnt[1] == 2)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    m.lauf(m.b48 + 500)
    m.akq(m.b48 + 10, 1, 2)
    a1 = m.dt_abgel
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    m.lauf(m.b48 + 1090)
    m.akq(m.b48 + 1087, 1, 2)
    melde("dt_abgel gesättigt auf s8: d = −941 → −128, d = +136 → +127", a1 == -128 and m.dt_abgel == 127
          and (m.sync_st() >> 16) & 0xFF == 0x7F)

    print("4  UE: Epochenbefehl um SF0/62, erzwungene Neusuche, rx_en, Abbruch, CFO-Vorwert")
    m = Ablauf()
    m.lauf(25001)
    m.akq(25000, 1, 2)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    soll = m.soll
    del m.ereignisse[:]
    m.lauf(soll - 4)
    m.akq(soll - 5, 1, 2, soll - 3)               # d = −4, wirkt bei soll − 3: altes Raster steht in SF0/61
    del m.ereignisse[:]
    m.lauf(soll + 140)
    sy = [e[1:3] + e[4:] for e in ev(m, "sym")]
    melde("d = −4, Befehl wirkt vor dem alten SF0/62: Ereignis SF0/62 bei soll − 3 mit cur_base = soll − 4 (= s + 1)",
          sy == [(soll - 3, soll - 4, 0, 62), (soll - 4 + 68, soll - 4 + 68, 0, 63), (soll - 4 + 136, soll - 4 + 136, 1, 0)])
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    soll = m.soll
    del m.ereignisse[:]
    m.lauf(soll + 6)
    sy0 = [e[1:3] + e[4:] for e in ev(m, "sym")]
    m.akq(soll - 4, 1, 2, soll + 7)               # d = −3, wirkt erst in SF0/62
    del m.ereignisse[:]
    m.lauf(soll + 140)
    sy = [e[1:3] + e[4:] for e in ev(m, "sym")]
    melde("d = −3, Befehl wirkt nach dem Beginn von SF0/62: SF0/62 mit alter Basis, SF0/63 drei Abtastwerte früher",
          sy0[-1] == (soll, soll, 0, 62) and sy == [(soll + 65, soll + 65, 0, 63), (soll + 133, soll + 133, 1, 0)])
    m = Ablauf()
    m.lauf(500)
    del m.ereignisse[:]
    m.neu()
    melde("neu in Zustand 1: nur neuer Suchstart (t + 63), kein ev_loss, kein Zähler (E4)",
          m.ereignisse == [("start", 500, 563, 0, 0, 0, 0)] and m.cnt == [0] * 5)
    m.lauf(20005)
    m.akq(20000, 1, 2)
    m.lauf(23000)
    del m.ereignisse[:]
    m.neu()
    melde("neu in Zustand 2: Verlust (ev_loss, cnt_sy[2], sy_start), frei bleibt",
          [e[0] for e in m.ereignisse] == ["verlust", "zaehl", "start"] and m.z == Z_SUCHE and m.synced == 0
          and m.cnt == [0, 0, 1, 0, 0])
    m.lauf(40005)
    m.akq(40000, 1, 2)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    m.lauf(m.b48 + 300)
    del m.ereignisse[:]
    m.rx_en(0)
    melde("rx_en = 0 in Zustand 3: sy_stop, synced ← 0 ohne ev_loss, Zustand 0",
          m.ereignisse == [("stop", m.t)] and m.z == Z_RUHE and m.synced == 0 and m.synced_once == 1)
    del m.ereignisse[:]
    m.lauf(m.t + 40000)
    m.rx_en(1)
    melde("rx_en = 1 aus der Ruhe mit geschriebenem Ring: sy_start_n = t + 63",
          m.ereignisse == [("start", m.t, m.t + 63, 0, 0, 0, 0)] and m.z == Z_SUCHE)
    m.akq(m.t - 5, 1, 2)
    m.lauf(m.t + 500)
    del m.ereignisse[:]
    m.rx_en(0)
    melde("rx_en = 0 in Zustand 2: kein sy_stop (E5)", m.ereignisse == [] and m.z == Z_RUHE)
    m = Ablauf()
    m.lauf(20005)
    m.akq(20000, 1, 2)
    m.lauf(27000)
    m.abbruch()
    del m.ereignisse[:]
    m.lauf(0)
    melde("abbruch in Zustand 2: im ersten Abtastwert der neuen Zählung Verlust und sy_start_n = 63",
          m.ereignisse == [("verlust", 0), ("zaehl", 0, 2), ("start", 0, 63, 0, 0, 0, 0)] and m.z == Z_SUCHE)
    m = Ablauf()
    m.lauf(679)                                   # altes Raster (E = 0): Symbolbeginn bei 680
    m.akq(670, 1, 2, 681)                         # Befehl wirkt erst bei t + 2
    m.lauf(900)
    sy = ev(m, "sym")
    melde("erster Fang, Befehl wirkt bei t + 2, Symbolbeginn des alten Rasters bei t + 1: kein Ereignis (E10)",
          [e[1:] for e in sy[:2]] == [(739, 739, 0, 0, 63), (807, 807, 0, 1, 0)])
    m = Ablauf(ktx_n=0, ktx_dtheta=0xAAAA)
    m.lauf(20005)
    m.akq(20000, 0x1234, 2)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    p1 = ev(m, "start")[-1][6]
    m.lauf(m.b48 + 1040)
    m.ende()
    m.ktx(2, 0xBBBB)
    del m.ereignisse[:]
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    melde("sy_cfo_prev = sync_cfo bei ktx_n = 0, sonst ktx_dtheta", p1 == 0x1234 and ev(m, "start")[-1][6] == 0xBBBB)
    m.lauf(m.b48 + 100)
    del m.ereignisse[:]
    m.det()
    m.s1fehl()
    m.s1fehl()
    melde("det → cnt_sy[3], s1fehl → cnt_sy[4]", m.cnt[3:] == [1, 2] and [e[2] for e in m.ereignisse] == [3, 4, 4])
    m = Ablauf()
    m.lauf(20005)
    m.akq(20000, 1, 2)
    m.lauf(30000)
    del m.ereignisse[:]
    m.akq(29990, 0x999, 3)
    m.ende()
    melde("akq und ende in Zustand 2: nur sync_cfo_roh (E9)", m.ereignisse == [] and m.sync_cfo_roh == 0x999
          and m.sync_cfo == 1 and m.z == Z_FOLGT)

    print("5  BS: Rechenbeispiele der Naht §15 Nr. 7 (b48 = 200 000), Ränder des Bereichs")
    m = Ablauf(rolle="bs", rx_offset=20344)
    melde("BS: mit rx_en sofort Zustand 4", m.z == Z_LAEUFT)
    m.lauf(199999)
    n_vor = len(ev(m, "sym"))
    del m.ereignisse[:]
    m.lauf(200003)
    melde("RA-Suche: sy_start_n = b48 + 63 = 200 063, sy_lim_n = 201 087, ohne Filter, Zustand 5",
          [e[0] for e in m.ereignisse] == ["sym", "start"] and m.ereignisse[1] == ("start", 200000, 200063, 1, 201087, 0, 0)
          and m.z == Z_RASUCHE and m.b48 == 200000 and n_vor == (199999 - (20344 + 2312) % SYM) // SYM + 1)
    rahmen = m.ereignisse[0][3]
    del m.ereignisse[:]
    m.lauf(200360)
    del m.ereignisse[:]
    m.akq(200353, 0xABCD, 0x77)
    melde("s = 200 353: rach_timing 14, ra_stb mit ra_n0 = 200 354, Rahmen des Fensters, ra_cfo; ev_acq; Zustand 4",
          m.ereignisse == [("akq", 200360), ("ra", 200360, 200354, rahmen, 14, 0xABCD)] and m.z == Z_LAEUFT
          and m.dt == 14 and m.letzte == 1 and m.sync_t == 200353)
    m.lauf(200000 + RAHMEN + 510)
    del m.ereignisse[:]
    m.akq(200000 + RAHMEN + 500, 0x1, 0x2)
    melde("s = b48 + 500: rach_timing 161 → kein Auftrag, CNT_SYNC_ABGEL + 1, dt_abgel = 127 (gesättigt), ev_acq",
          m.ereignisse == [("akq", m.t), ("zaehl", m.t, 1)] and m.cnt == [0, 1, 0, 0, 0] and m.dt_abgel == 127
          and m.letzte == 2 and m.n_akq == 2 and m.n_ra == 1)
    m = Ablauf(rolle="bs")
    gut = True
    for rt, an in ((-16, 1), (-17, 0), (64, 1), (65, 0), (0, 1)):
        m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
        s = m.b48 + RT_OFF + rt
        m.lauf(s + 8)
        del m.ereignisse[:]
        m.akq(s, 5, 6)
        ra = ev(m, "ra")
        gut &= (len(ra) == an) and (not an or (ra[0][2], ra[0][4]) == (s + 1, rt)) and m.z == Z_LAEUFT
    melde("Bereich −16 … +64: −16, 0, 64 mit Auftrag, −17 und 65 ohne (cnt_sy[1])", gut and m.cnt[1] == 2 and m.n_ra == 3)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    m.lauf(m.b48 + 1100)
    del m.ereignisse[:]
    m.ende()
    melde("RA-Fenster ohne Akquisition: Zustand 4, letzte = 4, kein Zähler", m.z == Z_LAEUFT and m.letzte == 4
          and m.ereignisse == [] and m.frei == 0 and m.synced == 0)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    m.lauf(m.b48 + 100)
    del m.ereignisse[:]
    m.rx_en(0)
    e1 = list(m.ereignisse)
    m.lauf(m.t + 3000)
    m.rx_en(1)
    z1 = m.z
    m.rx_en(0)
    melde("rx_en = 0 in Zustand 5: sy_stop, Zustand 0, keine Symbolereignisse; in Zustand 4 ohne sy_stop",
          e1 == [("stop", m.b48 + 100)] and len(m.ereignisse) == 1 and z1 == Z_LAEUFT and m.z == Z_RUHE)

    print("6  Symbolraster: je Rahmen 512 Ereignisse, keine Lücke, kein doppeltes Ereignis über Epochenbefehle hinweg")
    gut, n_sym = True, 0
    for saat in range(5):
        z = _Zufall(77 + saat)
        m = Ablauf(fenster=6)
        m.lauf(12005 + saat)
        m.akq(12000 + saat, 1, 2)
        for _ in range(12):
            m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
            s = m.b48 + 951 + z.zahl(13) - 6
            t = s + 1 + z.zahl(14)
            m.lauf(t)
            m.akq(s, 1, 2, t + 1 + z.zahl(2))
        sy = ev(m, "sym")
        n_sym += len(sy)
        nr = [e[3] * 512 + e[4] * 64 + e[5] for e in sy]
        gut &= all(b - a == 1 for a, b in zip(nr, nr[1:]))
        gut &= all(0 <= b[2] - a[2] - SYM + 6 <= 12 for a, b in zip(sy, sy[1:]))
    melde("5 Läufe mit je 12 Neusuchen und d = −6 … +6: Symbolnummern lückenlos aufsteigend, Abstand 68 ± 6", gut,
          "(%d Symbolereignisse)" % n_sym)
    m = Ablauf(rolle="bs")
    m.lauf(3 * RAHMEN)
    sy = ev(m, "sym")
    melde("BS: Symbolereignisse ab dem ersten Symbolbeginn alle 68 Abtastwerte, Rahmenzähler 65 535 → 0",
          sy[0][1] == 0 and sy[0][3:] == (65535, 7, 30) and all(b[1] - a[1] == SYM for a, b in zip(sy, sy[1:]))
          and len(sy) == 3 * RAHMEN // SYM + 1 and sy[34][3:] == (0, 0, 0))

    print("7  Vektoren: Lesen und Schreiben, Wiederholbarkeit, jeder Übergang kommt vor")
    fl = faelle()
    uebergaenge = set()
    alle_ev = set()
    gut = True
    n_ev = 0
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        for b in fl:
            pfad = os.path.join(tmp, b.name + ".txt")
            with open(pfad, "w") as f:
                f.write(kopf_zeile(b.kopf) + "\n" + "".join(stim_zeile(op, t, a) + "\n" for op, t, a in b.schritte))
            kopf, schritte = lies_stimulus(pfad)
            gut &= kopf == b.kopf and schritte == b.schritte
            s1, n1 = spiele(kopf, schritte)
            s2, _ = spiele(b.kopf, b.schritte)
            gut &= s1 == s2
            n_ev += n1
            vor = 0
            for zeile in s1:
                w = zeile.split()
                alle_ev.add(w[0] if w[0] != "zaehl" else "zaehl%s" % w[2])
                if w[0] == "zst":
                    uebergaenge.add((vor, int(w[3])))
                    vor = int(w[3])
    melde("%d Fälle, %d Ereignisse: stim.txt gelesen = geschrieben, Soll wiederholbar" % (len(fl), n_ev), gut)
    soll_u = {(0, 1), (1, 2), (2, 3), (3, 2), (3, 1), (2, 1), (1, 1), (3, 0), (2, 0), (1, 0), (0, 4), (4, 5), (5, 4), (5, 0),
              (4, 0)}
    melde("Übergänge in den Fällen: %s" % " ".join("%d→%d" % u for u in sorted(uebergaenge & soll_u)),
          soll_u <= uebergaenge, "fehlt: %s" % sorted(soll_u - uebergaenge) if not soll_u <= uebergaenge else "")
    soll_e = {"sym", "start", "stop", "epoche", "ra", "akq", "gewinn", "verlust", "zaehl0", "zaehl1", "zaehl2", "zaehl3",
              "zaehl4", "zst"}
    melde("jede Ereignisart kommt in den Fällen vor", soll_e <= alle_ev, "fehlt: %s" % sorted(soll_e - alle_ev)
          if not soll_e <= alle_ev else "")

    print("8  nur48 (Messung) gegen den vollen Lauf: dieselben Zustände und Ereignisse außer sym")
    gut, n_z = True, 0
    for saat in range(24):
        for rolle in ("ue", "bs"):
            a = _zufallslauf(500 + saat, rolle, False)
            c = _zufallslauf(500 + saat, rolle, True)
            gut &= a == c
            n_z += len(a[0])
    melde("48 Zufallsläufe (UE und BS, halt 0 … 5, fenster 0 … 5): %d Zustände gleich" % n_z, gut)

    print("9  Zahlenbereiche")
    m = Ablauf(nur48=True)
    m.lauf((1 << 32) - 34360)                     # Fang so, dass das nächste Suchfenster über 2^32 hinweg reicht
    m.akq((1 << 32) - 34365, 1, 2)
    m.lauf(m.t + 2 * RAHMEN, halt_bei=("start",))
    st = ev(m, "start")[-1]
    del m.ereignisse[:]
    s = (m.b48 + 951) & M32
    m.lauf(m.t + 960)
    m.akq(s, 1, 2)
    melde("Indizes über 2^32 hinweg: b48, Grenze und Soll modulo 2^32, d als s32, epoch_t auf 48 bit erweitert",
          st[2] == m.b48 == (1 << 32) - 500 and st[4] == 587 and m.soll == 452 and m.dt == 0 and m.letzte == 1
          and m.ereignisse[0] == ("epoche", m.t, (1 << 32) + s32(s + 1)) and m.ereignisse[0][2] > M32)
    ok = zaehler[1] == 0
    print("SYNC_ABLAUF %s %d Prüfungen" % ("PASS" if ok else "FAIL", zaehler[0]))
    return ok


if __name__ == "__main__":
    if "--selbsttest" in sys.argv:
        sys.exit(0 if selbsttest() else 1)
    elif "--vektoren" in sys.argv:
        o = sys.argv[sys.argv.index("--vektoren") + 1]
        print("%d Fälle nach %s" % (schreibe_vektoren(o), o))
    elif "--soll" in sys.argv:
        i = sys.argv.index("--soll")
        k, s = lies_stimulus(sys.argv[i + 1])
        zeilen, n = spiele(k, s)
        with open(sys.argv[i + 2], "w") as f:
            f.write("\n".join(zeilen) + "\n")
        print("%d Schritte, %d Ereignisse nach %s" % (len(s), n, sys.argv[i + 2]))
    else:
        print(__doc__)
