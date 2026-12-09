# Einbauplan: HNAP-NG-Datenschlitz in das bestehende FPGA-Design und die Software

Stand 2026-11-27. Nur gelesen und gerechnet; kein RTL, kein Bau, keine Simulation. Kürzel: `F/` = `/home/kevin/claude-ralph/hnap/fpga/` (eingefroren, nur gelesen), `N/` = `/home/kevin/claude-ralph/hnap/ng/`, `H/` = `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/src/`, ARCH = `F/docs/ARCHITEKTUR.md`, PLAN = `F/docs/IMPLEMENTIERUNGSPLAN.md`, SA = `N/fpga/schlitz_architektur.md`, LA = `N/fpga/ldpc_architektur.md`, PE = `N/mac/protokoll_entwurf.md`, LF = `N/sim/ergebnis/ldpc_fest.txt`, LT = `N/sim/ergebnis/leiter.txt`, NF = `N/sim/ergebnis/nachfuehrung.txt`.
**(S)** = Schätzung mit Rechenweg, **(L)** = eigene kleine Rechnung (python3, Rechenweg im Text); sonst `Datei:Zeile`. Wo LA mit 504 Zellen und 6/8/5 bit rechnet, gilt LF (520 Zellen, W_K/W_L/W_R = 6/9/6, Normierung ⌊3x/4⌋, LF:6-17).
**Stand LDPC-RTL (gelesen 01:07):** `N/rtl/ng_ldpc_rom.v` und `N/rtl/ng_ldpc_enc.v` liegen vor; der Kodierer gibt die E Bits schon bitverschachtelt in Sendereihenfolge aus (`ng_ldpc_enc.v:3-11`), Auftrag `job_stufe[3:0], job_rv[1:0]` (`:78-79`), höchstens 11 413 Takte (Stufe 14, `:54`), 567 LUT, 474 FF, 1 RAMB18 (`:61-64`); Prüfstand `N/tb/ldpc_enc/ergebnis.txt:5` PASS 939/0. `ng_ldpc_dec.v` fehlt noch.

## 0. Ergebnis

- **Stufe A braucht keine Änderung an Zeitbasis, Sync, Kanalschätzung, Entzerrer, Viterbi und Backend:** diese Module bleiben für die Steuerkanäle (DLCTRL, ULCTRL, Sync-Info, RA) im alten Format; die Datenschlitze bekommen einen zweiten, neuen Empfangspfad. `F/rtl` bleibt auch im neuen Baum bytegleich; 13 Zusammenbau- und Randmodule entstehen als `ng_*`-Kopien.
- **Umschaltung je Symbol über die ladbare Symboltabelle:** zwei neue Typen 11 = NG_REF, 12 = NG_DATA (Typen 11–15 frei, `hnap_symtab.v:7-8`, ARCH:815).
- **Stufe (4 bit):** wie heute per MAC-Nachricht ausgehandelt, nicht je Schlitz gesendet; die Nachrichtenfelder reichen (mcs:5/:5/:4, `H/mac/mac_messages.h:68,73,112`). Im PL werden `UE_ID`, `USERTAB` und das `TX_DESC`-Byte um 1 bit breiter. Hindernis ist die Grenze `NUM_MCS_SCHEMES = 7` im HNAP-Baum (`H/phy/phy_common.h:33`, `H/mac/mac_ue.c:96,112`).
- **Paketgrößen 26–433 Byte passen** in TXMEM (512 Byte je Schlitz, ARCH:769) und RXQ (`len` 12 bit, ARCH:1400); der Bitspeicher des Senders (Datenbank 4096 bit, `hnap_tx_coder.v:32`) ist für E = 4160 zu klein und wird anders aufgeteilt (bleibt 1 RAMB18).
- **Zeitsteuerung passt**, wenn der Tiefpass G33 einen Abtastwert vorausrechnet: dann hält der Vertrag „tx_stb < 16 Takte nach ant_stb“ (`hnap_top.v:183-186`). Laufzeit +17 Abtastwerte, PTT-Nachlauf ≥ 34 (S).
- **Erster Funkversuch schon nach dem Sender** (Meilenstein M1: BS sendet NG-Schlitze, UE zeichnet IQ mit `iqcap` auf, Dekodierung offline mit `N/sim`), voller Versuch BS ↔ UE nach dem PL-Empfänger (M2).
- **Aufwand Stufe A (S, §1.10):** ≈ 26 200 LUT = 49 %, 67,5 Kacheln = 48 %, 45 DSP = 20 %; der schlechteste Pfad (`hnap_demap_soft`, +0,338 ns, SA:190) bleibt, weil der alte Demapper für die Steuerkanäle bleibt.

## 1. Stufe A „neuer Datenschlitz im alten Rahmen“

### 1.1 Grundsatz
Alt bleiben DLCTRL (DL 0/1), Pilotsymbol `3+15s`, S0a/S0b/S1/Sync-Info (DL-SF0 59–62), ULCTRL (UL 30/32), RA-Burst (UL-SF0 49–54) (ARCH:632-637). Neu sind die Datenschlitze DL `4+15s … 17+15s` und UL `15s (+4 für s ≥ 2) … +13` (ARCH:471-474): Symbol 0 = NG_REF, Symbole 1–13 = NG_DATA. Der alte CFO-Regler hält Δθ im Kontext weiter aktuell (UE über die Piloten von DLCTRL, `3+15s`, Sync-Info); der NG-Pfad liest θ, Δθ, n_ref als Vorwissen (SA:55) und schreibt in Stufe A nichts zurück. Kanalmittelung über Schlitze (NF) folgt nach M2, weil sie ≥ 22 Kontextworte braucht und nur 14 frei sind (`hnap_ctx_ram.v:17`).

### 1.2 Module

| Modul (heute) | Fundstelle | Stufe A | Ort |
|---|---|---|---|
| Zeitbasis, PTT, Ratenwandler, FIFOs, Ringpuffer, Lader, NCO, beide FFT, CORDIC, divu, Sync, `hnap_chest`, `hnap_eq_track`, `hnap_ctx_ram`, `hnap_cellfifo`, `hnap_demap_soft`, `hnap_softbuf`, `hnap_viterbi27`, `hnap_descr_crc`, `hnap_rx_backend`, Coderbausteine, `hnap_ilv_rom`, `hnap_rxq`, `hnap_dbg` | ARCH:260-288 | unverändert (Steuerkanäle, Sync; `hnap_ilv_rom` nur noch für den FEC-Job, ARCH:975) | `F/rtl` (Kopie) |
| `hnap_symtab` | `hnap_symtab.v:3-9` | Modul gleich, Inhalt `symtab_ng1.hex` (§1.3) | ROM |
| `hnap_cellmap` → `ng_cellmap` | ARCH:815 | Regeln für Typ 11/12 | `N/rtl` |
| `hnap_mapper` → `ng_mapper` | ARCH:823 | NG-Konstellation, 40 Zellen je Datensymbol | `N/rtl` |
| `hnap_ofdm_tx` → `ng_ofdm_tx` | `hnap_ofdm_tx.v:5-10` | REF, NG-Piloten, Fenster W1 | `N/rtl` |
| `hnap_tx_coder` → `ng_tx_coder` | `hnap_tx_coder.v:8-12,30-33` | Datenslot über `ng_ldpc_enc`, neue Bankaufteilung | `N/rtl` |
| `hnap_tx_ctl` → `ng_tx_ctl` | `hnap_tx_ctl.v:9-10,43` | Typ 11/12 als Datenkanal, Stufe 4 bit, rv 2 bit | `N/rtl` |
| `hnap_tx_top` → `ng_tx_top` | ARCH:845-847 | + `ng_ldpc_enc`, `ng_ldpc_rom` Port a, `ng_txlp` | `N/rtl` |
| `hnap_slotctl` / `hnap_slotctl_bs` → `ng_slotctl` / `ng_slotctl_bs` | `hnap_slotctl.v:21-29`, `hnap_slotctl_bs.v:37-44` | NG-Ablauf für Typ 11/12 | `N/rtl` |
| `hnap_rx_chain` → `ng_rx_chain` | `hnap_rx_chain.v:23-29,147-148` | Arbiter +2 Kennungen, Stromweiche, `ng_rx_slot` | `N/rtl` |
| `hnap_usertab`, `hnap_axil_regs`, `hnap_regs.yaml` → `ng_*` | `hnap_usertab.v:3,16,21`; ARCH:767 | Felder 4 bit, Register `NG_CFG` | `N/rtl` |
| `hnap_core`, `hnap_top` → `ng_core`, `ng_top` | `hnap_core.v:491,539`; `hnap_top.v:30` | RXQ-Erzeuger 3, `ue_id[11:8]`, VERSION | `N/rtl` |
| neu | SA:49; LA §2–§4 | `ng_ldpc_rom` ✓, `ng_ldpc_enc` ✓, `ng_ldpc_dec`, `ng_ref_est`, `ng_wiener` (+V-ROM), `ng_eq`, `ng_demap_ml`, `ng_softbuf`, `ng_txlp`, `ng_rxq_pack`, Hülle `ng_rx_slot` | `N/rtl` |

Entfällt in Stufe A nichts physisch; ungenutzt werden die Datenslot-Zweige von `hnap_tx_coder` (kind 0/3) und `hnap_rx_backend` (Typ 0/1/4, Längentafel `hnap_rx_backend.v:178-193`) sowie Port a von `hnap_ilv_rom`. `hnap_chest`/`hnap_eq_track` können erst fallen, wenn RA und Steuerkanäle ein REF haben (Stufe C, −3 004 LUT, SA:185).

### 1.3 Sendeseite – Nahtstellen

**Symboltabelle `symtab_ng1.hex`:** DL und DL-SF0: `4+15s` NG_REF (slot s, first), `5+15s … 16+15s` NG_DATA, `17+15s` NG_DATA (last); pilot = pn_reset = 0; `3+15s` bleibt NUR_PILOT, DL-SF0 49–58 unverändert. UL und UL-SF0: erstes Schlitzsymbol NG_REF, 13 Folgesymbole NG_DATA; RA-Block unverändert. Erzeugung wie heute (`F/tools/gen_roms.py`, ARCH:725-727), dieselbe Tafel für die Startprüfung der Software (ARCH:1555 F10).

| Naht | heute (Beleg) | Stufe A |
|---|---|---|
| Kanalerkennung `tx_ctl` | Kanaltypen DATA, DLCTRL, SYNCINFO, ULCTRL, RA_REQ (`hnap_tx_ctl.v:9-10`); BS: Piloten auch in leeren Slots, Zellen nur mit gültigem Deskriptor (`:14-17`, ARCH:821); UE: nur zugewiesen und gültig (`:19-25`) | + Typ 11/12 als Datenkanal; BS sendet REF und NG-Piloten immer, Zellen nur mit Deskriptor; UE unverändert; `la_on` für 11/12 wie DATA |
| Coder-Auftrag | `job_kind[2:0], job_mcs[2:0], job_par, job_slot[1:0]` (`hnap_tx_coder.v:59-62`) | kind 0/3 → `ng_ldpc_enc`: `job_stufe[3:0], job_rv[1:0]` (A: rv = 0) + par, slot; Bytes über den TXMEM-Port (`txm_idx[8:0]`, 433 < 512); kind 1/2/4/5 unverändert über den Faltungskode |
| Bitspeicher `tx_bit_ram` 16384 × 1 | Daten `{0, bank, tab[i]}` 0…8127, Steuer ab 8448 (`hnap_tx_coder.v:30-33`, ARCH:848-851) | Daten linear in Sendereihenfolge f ab Basis bank·4160 (Bank 1 endet bei 8319 < 8448), Zähler startet an der Basis, kein Addierer; Steuerbereich unverändert; weiter 1 RAMB18 |
| Mapper-Auftrag | `sym_mcs = lat_desc<p>[8s+6:8s+4]` (`hnap_tx_ctl.v:43`) | `sym_stufe = lat_desc<p>[8s+6:8s+3]`; Qm = 2/4/6/8 für Stufe 0–4/5–8/9–11/12–14 (`N/sim/stufen.py:17-20`) |
| `ng_mapper` | Bits sequenziell, MSB-first in bps-Gruppen, liquid-QAM s20.8 mit 1/√40 (ARCH:754, 823) | Lesen unverändert sequenziell (Kodierer hat schon verschachtelt), 40 Zellen je NG_DATA, 520 je Schlitz; ROM nach TS 38.211 (gerade Bits I, ungerade Q, SA:128) mit Einheit 316 312, 256QAM-Achse 363 900 (SA:117) |
| `ng_cellmap` | `cls`, `pilot_idx[2:0]`, `ndata` (ARCH:815) | Typ 12: DATA auf Bins 1–22, 42–63 ohne 6, 17, 47, 58; PILOT auf 47, 58, 6, 17 = Träger −17, −6, 6, 17 (`schlitz.py:31`); Typ 11: PILOT auf den 22 geraden Trägern; `pilot_idx` 5 bit |
| Mapper → `ofdm_tx` (N1) | `cell_valid, cell_bin, cell_i/q` s20.8, Reihenfolge beliebig (`hnap_ofdm_tx.v:36-39`) | Signale gleich; Zellfolge aufsteigende Frequenz wie `schlitz.py:75` (SA:202) |
| `ng_ofdm_tx` | Pilot ±331 751 aus `hnap_mseq` (`hnap_ofdm_tx.v:5-9`) | Typ 11: (±1 ± j)·316 312 aus fester Folge (`schlitz.py:46-48`, 44 bit); Typ 12: ±316 312 aus 52-bit-Tafel (`schlitz.py:77`), Symbolzähler m ab Typ 11; W1 (SA:130) nur an IFFT-Symbolen, Präambeln bleiben ROM-gleich; Schalter `NG_CFG.win_en` |
| `ng_txlp` (neu) | Kernausgang über `hnap_dbg` an `hnap_rate_tx` (`hnap_core.v:12`) | G33 zwischen `ng_ofdm_tx` und `hnap_dbg`: 1 DSP, 66 Takte je Abtastwert (SA:131) < `CPS_MIN` 128 (ARCH:354); gibt y[n−1] mit dem `tx_stb` von n aus; `NG_CFG.txlp_en` = 0 reicht durch |

Gleiche Sendeleistung je Symbol: 40·331 751² = 44·316 312² (L, je 4,40·10¹²). Kodierzeit: Auftrag am lt-Punkt des REF (`LATCH_LEAD` = 2, ARCH:858), das erste Datenbit braucht der Mapper ein Symbol später → 3 Symbole = 26 112 Takte bei `CPS_MIN`, Kodierer ≤ 11 413 = 44 % (L).

### 1.4 Empfangsseite – Nahtstellen

| Naht | heute (Beleg) | Stufe A |
|---|---|---|
| Stufe UE | `mcs_dl = UE_ID[10:8]` (`hnap_core.v:491`, `hnap_rx_chain.v:77`); Broadcast MCS 0 (`hnap_slotctl.v:27`) | `stufe_dl = UE_ID[11:8]`; Broadcast-Stufe aus `NG_CFG.bc_stufe` |
| Stufe BS | `ut_mcs[2:0]` (`hnap_rx_chain.v:72`) zum Slotende (ARCH:904) | `ut_stufe[3:0]`, weiter zum Slotende (Qm erst für den Demapper nach Symbol 13 nötig) |
| Ablauf UE `ng_slotctl` | je Symbol Lader + `hnap_eq_track`, Zellen ins `hnap_cellfifo`; Datenslot nur nach DLCTRL (`hnap_slotctl.v:21-29`) | Typ 11/12 nur in zugewiesenen Schlitzen, sonst übersprungen (θ(t) = θ + Δθ·(t − n_ref) ist linear, ARCH:679-680; ohne Rückschreiben zulässig (S)). REF: `nco_rd` → Lader `job_fft = 0`, Fensterende Symbolbeginn + 65 (SA:26) → Rohstrom an `ng_ref_est` (R2, R3) → derselbe Lader-Auftrag mit `job_fft = 1` und Δθ' = Δθ + ε (SA:55-58) → R5–R8 → H an `ng_eq`. Datensymbol m: Lader `job_fft = 1`, Fensterende + 68·m, Δθ' → `ng_eq` D1. Nach m = 13: E1, E2 → `ng_softbuf` → `ng_ldpc_dec` |
| Ablauf BS `ng_slotctl_bs` | Nutzer aus `lat_assign`, `ctx_valid`, `job_drop = !ut_valid`, Fenster b+4…b+67, nächstes Symbol erst nach `done` (`hnap_slotctl_bs.v:37-44`) | gleiche Nutzerentscheidung; Typ 11/12 über den NG-Pfad mit Kontext = Nutzer, Fenster b+2…b+65; „erst nach done“ gilt für R- und D1-Schritte, E1/E2 laufen neben den Folgesymbolen |
| Lader/FFT | Vorrang `hnap_sync` > Symbolpfad (`hnap_rx_chain.v:27-29`) | kein neuer Auftraggeber; Weiche für `lo_raw_valid`/`lo_fft_valid` (`hnap_rx_chain.v:218`) nach Symboltyp an `hnap_eq_track` bzw. `ng_ref_est`/`ng_eq` |
| CORDIC | Kennung 0 sync > 1 chest > 2 eq_track, `TAGW` 4 (`hnap_rx_chain.v:147-148`) | + 3 `ng_ref_est`, 4 `ng_eq` (in dieser Rangfolge dahinter) |
| divu `FRAC` = 17 | 1 chest > 2 eq_track, `in_n` je Auftraggeber (`hnap_rx_chain.v:298`, ARCH:887) | + 4 `ng_eq` (Skala s = K_Qm/Σ\|Y_u\|², 2 Divisionen der Phasengerade, SA:64, 94), Zähler auf `FRAC` 17 vorskaliert |
| Backend | Datenslot Typ 0/1/4 mit `job_mcs` (`hnap_rx_backend.v:23-27`) | erhält keine Datenaufträge mehr; `ng_rx_slot`: `ng_softbuf` 2 × 8192 × 6 (SA:97; W_K = 6, LF:7) → `ng_ldpc_dec` {stufe, rv, bank, type, userid, frame, sf, slot, parity} → CRC16 wie `hnap_descr_crc.v:12-13` (die MAC hängt sie an, `H/mac/mac_bs.c:372`) → `ng_rxq_pack` |
| RXQ | Schreib-Arbiter paketweise, Empfangskette vor TRACE (ARCH:1427-1428; `hnap_core.v:539`) | dritter Erzeuger: alt > NG > TRACE; `CNT_CRC_OK/BAD_DATA` (ARCH:1324) vom NG-Pfad |

Zeiten (SA:8-9, 68-69): REF-Kette ≈ 2 760 Takte < 8 704; E1 + E2 ≤ 8 305 < 2 Symbole bis zur nächsten Zellpuffer-Belegung; LDPC RV0 ≤ 90 280·520/504 ≈ 93 150 Takte (L, aus LA:11) = 23 % des Budgets von 398 438 (LA:52-55).

### 1.5 Register und Paketformat

| Register | heute | Stufe A |
|---|---|---|
| `UE_ID` 0x080 | `[3:0] userid, [4] associated, [10:8] mcs_dl` (ARCH:1301; `hnap_regs.yaml:321`) | `[11:8] stufe_dl` |
| `TX_DESC0/1` 0x0A0/0x0A4 | Byte `{valid, mcs[2:0], 4'b0}` (ARCH:1307; `hnap_regs.yaml:386-410`) | Byte `{valid, stufe[3:0], rv[1:0], 0}`; rv = 0 bis Stufe B (Belegung schon jetzt festlegen) |
| `USERTAB` | `[0] valid, [3:1] ul_mcs, [4] ctx_valid` (`hnap_usertab.v:3`; ARCH:1239) | `[0] valid, [4:1] ul_stufe, [5] ctx_valid` |
| `NG_CFG` 0x150 (neu) | nach `STAT_STROBE` 0x144 nichts belegt (ARCH:1326) | `[3:0] bc_stufe` (Vorgabe 2, §1.7), `[8] win_en`, `[9] txlp_en`; Reset 0, Pflichtschritt der Software wie bei `RATE_SHIFT` (ARCH:1349-1350) |
| `VERSION`/`FEATURES` | 0x0001_0040 / 0x1F (ARCH:1342-1343) | 0x0002_0000 / Bit 5 = NG |
| RXQ-Kopf | `0xA5`, W0 `mcs[2:0]`, 4 Kopfworte (ARCH:1400-1404, `hnap_rxq_pack.v:9-12`) | NG-Datenpakete `0xA6`, 5 Kopfworte: W0 `{0xA6, type, userid, stufe[3:0], len[11:0]}`; W1 `{frame, sf, slot, rv[1:0], crc_ok, parity, syn_ok, durchläufe[5:0]}`; W2 Δθ' des Schlitzes; W3 `{τ s16 in 1/8 Abtastwert, E[37:22]}`; W4 Mantissen Σ\|Y_g\|², Σ\|Y_u\|² je 16 bit (SNR rechnet die PS); Steuerkanäle bleiben `0xA5` |

`tb/ap31` gleicht die YAML-Datei mit dem Text von ARCH §8 ab (ARCH:767): im neuen Baum ARCH §8 mitziehen.

### 1.6 Software (`F/sw`, Überlagerungs-Build, MAC unverändert)

| Größe | Entstehung heute | Stufe A |
|---|---|---|
| Stufe | `hnap_pl -u/-m` → `mac_ue_req_mcs_change` (`hnap_pl_main.c:79-80,124-125`) → `mac_bs_set_mcs` → `dl_mcs_info`/`ul_mcs_info` (`H/mac/mac_bs.c:154-177`); UE nimmt nur Werte < 7 an (`H/mac/mac_ue.c:96,112`) | `mac_ue.c` als Kopie im Build mit 15 statt `NUM_MCS_SCHEMES` (Muster `F/sw/Makefile:50-55`); per `-I` nicht zu überdecken, weil `phy_ue.h` `"phy_common.h"` aus dem eigenen Verzeichnis holt (`H/phy/phy_ue.h:22`) |
| Stufe → PL | `UE_ID` (`phy_pl_ue.c:73-74,86-89`), `USERTAB` aus `ul_mcs` (`phy_pl_bs.c:143-151`), `TX_DESC` `0x80 \| mcs<<4` (`phy_pl_bs.c:188`, `phy_pl_ue.c:139`), Prüfung `mcs >= 7` (`phy_pl_bs.c:177`, `phy_pl_ue.c:128`) | 4-bit-Felder über die Index-Tafel (§1.7), Grenze 15 |
| Paketgröße | `get_tbs_size`: 7 Werte in bit (`pl_tbs.c:16-21`) → `lchan_create(tbs/8, CRC16)` (`H/mac/mac_bs.c:371-372`, Broadcast `:546`), UE `slotsize` (`H/mac/mac_ue.c:184`) | 15 Werte k = 208 … 3 464 bit (L, `stufen.py:23-27`) |
| Zuteilung | MAC-Scheduler → `phy_assign_*` → `ASSIGNp`, `COMMIT` (`phy_pl_bs.c:222`, ARCH:1432-1434); UE: DLCTRL → `mac_ue_set_assignments` → Scheduler → `phy_map_ulslot` (ARCH:1547) | unverändert |
| Empfang | `pl_read_pkt`, `mcs` 3 bit (`pl_common.c:111-125`) | `0xA6` erkennen, W4 lesen, Messwerte in die Statistik |
| Start | `pl_init_common`, SYMTAB-Prüfung gegen `symtab_v1.h` (ARCH:1555) | `NG_CFG` schreiben, `symtab_ng1.h`, `hnap_regs.h` aus `ng_regs.yaml` |
| Prüfmuster (neu) | – | `hnap_pl --ng-muster STUFE`: BS belegt alle DL-Schlitze mit Zählermuster + CRC16 (für M1) |

### 1.7 Stufe 4 bit und Paketgrößen

- **Signalisierung:** keine Änderung auf der Funkstrecke; Verlust einer Stufennachricht fängt das vorhandene Quittieren/Wiederholen/Zurückfallen ab (`H/mac/mac_bs.c:432-456`). Gilt bis Stufe C, wo jede Zuteilung ihre Stufe trägt (PE:72).
- **Index → Stufe:** Die MAC nimmt Index 0 für Broadcast (`H/mac/mac_bs.c:546,556`) und für jeden neuen Nutzer (`:36-37`). Fragmente sind auf 32 begrenzt (`fragNr` 5 bit, `H/mac/mac_fragmentation.c:25`), Kopf + CRC 5 Byte (`H/mac/mac_bs.c:618`), MTU 1550 (`H/mac/mac_config.h:39-41`) → größter Rahmen 32·(TBS − 5): Stufe 0 672 B, Stufe 1 1 216 B, Stufe 2 1 920 B (L). **Empfehlung:** Tafel in `pl_tbs.c`: Index 0 → Stufe 2 (65 B ≥ heutige 62 B, 2,78 dB bei 1 %, LT:6), Index 1 → Stufe 0, Index 2 → Stufe 1, Index n ≥ 3 → Stufe n; `bc_stufe` = 2. Stufe 0/1 nur mit TAP-MTU ≤ 658 bzw. ≤ 1 202 (L: 672 − 14, 1 216 − 14).
- **Größen:** TXMEM 2 × 4 × 512 B (ARCH:769); RXQ nutzbar 4 092 Worte (ARCH:920) → 35 volle NG-Pakete (L: 4 092/(5 + 109)); `pl_pkt.b[4096]` (`phy_pl.h:45,55`).

### 1.8 Zeitsteuerung mit Fenster und Tiefpass

| Punkt | heute | mit W1 + G33 |
|---|---|---|
| Kern → `hnap_rate_tx` | `tx_stb` 3 Takte nach `tb_stb` (`hnap_ofdm_tx.v:48`); Index-Vertrag „< 16 Takte, vor dem nächsten `ant_stb`“ (`hnap_top.v:183-186`) | G33 im Durchlauf bräuchte 66 Takte → Vertrag verletzt; mit Vorausrechnung (y[n−1]) bleibt `tx_stb` ≈ 4 Takte (S) |
| `TX_DELAY` | 16 Worte bei 2,048 MS/s (`hnap_top.v:33`) | unverändert (bezogen auf den Kernausgang) |
| Laufzeit | `LAT_LOOP` = 18 (ARCH:959); `UL_OFFSET_SMP` = `RX_OFFSET_SMP` = `LAT_LOOP` (ARCH:399-400) | +16 (G33) +1 (Register) → 35 (S); Offsets wieder = `LAT_LOOP`, dann bleibt `rach_timing` im Kabelaufbau 0…32 (ARCH:499-502); TA 8 bit reicht ohnehin (`H/mac/mac_messages.h:63`) |
| PTT | `lead` 68, `tail` 0 (ARCH:589) | `tail` ≥ 34 = 32 Nachlauf G33 + 1 W1 + 1 Register (SA:40 nennt 33 ohne Register) |
| Empfang UE | Epoche aus S1 (ARCH:484-486) | verschiebt sich mit der Filterlaufzeit der BS von selbst |
| Kodierfrist | `LATCH_LEAD` = 2 reicht für Coder ≤ 4 538 (ARCH:857-858) | ≤ 11 413 Takte in 3 Symbolen, §1.3 |

### 1.9 Prüfstände (`F/tb/run_all.sh` fährt jedes Paket mit Makefile, `run_all.sh:49-58`; Zwecke PLAN:110-114, 144-776)

| Pakete | Stufe A |
|---|---|
| ap00 Gerüst, ap10 CRC/Scrambler/m-Seq, ap11 Faltung, ap12 Interleaver-ROM, ap14 FFT, ap15 CORDIC/divu, ap16 Zeitbasis/PTT, ap17 Viterbi, ap18 Demapper, ap19 NCO/Lader, ap23 Backend, ap24 Sync, ap25 Kanalschätzung, ap26 Entzerrer, ap30 Ratenwandler, ap32 Debug, apm1–3 Golden-Model, aph1 Harness | gültig ohne Änderung (Module bytegleich) |
| ap01 ROM-Generatoren, ap13 Symboltabelle/Zellenraster | erweitern: `symtab_ng1`, QAM-ROMs nach 38.211, REF-/Pilottafeln, G33, V-ROM; `ng_cellmap` |
| ap20 Coder/Mapper, ap21 OFDM-Sender, ap22 Sendekette | NG-Fassung gegen das Festkomma-Sendemodell (A1); alte Vektoren mit `win_en = txlp_en = 0` |
| ap27 Empfangskette UE, ap28 BS | NG-Fassung über `ng_rx_slot`; Steuerkanäle gegen die alten Erwartungen |
| ap31 AXI-Naht | `ng_regs.yaml` + ARCH §8 des neuen Baums |
| ap40 Systemschleifen | Hauptabnahme: HDL-BS ↔ HDL-UE, 15 Stufen, beide Richtungen, 128 und 390/391 Takte (ARCH:397-398) |
| ap41 Board-Bau, ap42 Stifte | neu bauen, neue `quellen.sha256` (ARCH:788-790) |
| ap50 Kosimulation, ap51 hnapctl, ap53 ARM-Bau, ap55 Inbetriebnahme | Tafeln, `0xA6`, `mac_ue`-Kopie, Registernamen, Neubau, Bitstrompfad |
| ap52 Funkfaden, ap54 Hochlauf | unverändert |
| ap56 | entfällt im neuen Baum (prüft die Basiskopie von F, PLAN:657-664) |
| neu `N/tb/` | `ldpc_enc` ✓, `ldpc_dec`, `tx_schlitz`, `ref_est`, `eq_demap`, `rx_schlitz` |

### 1.10 Aufwand (S)
Ist 21 183 LUT, 21 557 FF, 35 DSP, 55,5 Kacheln (ARCH:100-101). Dazu Schlitz +2 950 LUT/+2 750 FF/+10 DSP/+5 Kacheln (SA:180, ohne die dort abgezogenen Altmodule), Decoder ≈ 1 500/1 750/4 (LA:149; nach LF +1 bit Datenpfad, nicht neu geschätzt), Kodierer 567/474/0,5 und ROM 11/0/2,5 (gemessen, `ng_ldpc_enc.v:61-64`, `ng_ldpc_rom.v:44-45`); nichts entfernt → 26 211 LUT = 49,3 %, 26 531 FF = 24,9 %, 45 DSP = 20,5 %, 67,5 Kacheln = 48,2 % (L). Umbauschwelle 60 % LUT (ARCH:1192).

## 2. Stufe B „Wiederholung mit Zusatzredundanz“

| Was fehlt | PL | Software |
|---|---|---|
| Kennung des Blocks | Auftrag `{proc[2:0], neu}` an `ng_ldpc_dec`; Sender braucht keine (er kodiert aus TXMEM neu, LA:129-130) | Prozess je Nutzer und Richtung, NDI |
| Redundanzversion | `TX_DESC.rv` (§1.5) → Kodierer kann rv schon (`ng_ldpc_enc.v:14`, Stufenplatz k0/g0 `ng_ldpc_rom.v:24-25`); Empfang: Ratenrückgewinnung ab g0(rv) | Folge 0, 2, 3, 1 (PE:75), Abbruch nach 3 Wiederholungen (PE:126) |
| Softwertpuffer | H × 8192 × 9 bit = 2 RAMB36 je ausstehendem Block (LF:161), Summe gesättigt 9 bit (LF:8); Decoder für Ncb 8192, Stufe 14 bis 32 statt 46 Zeilen (LF:162) | Pufferplatz je Prozess, Freigabe bei CRC gut |
| Quittung | `crc_ok`, rv, proc im `0xA6`-Kopf | Rückkanal fehlt: DLCTRL trägt nur Nutzerkennungen, ULCTRL 16 Nutzbit (PE:24-25) |

**Kleinster brauchbarer Umfang (B1): Bündelung ohne Rückmeldung.** `NG_CFG.buendel` n ∈ {1, 2, 4}: der k-te Schlitz, den derselbe Nutzer in einem Teilrahmen zugeteilt bekommt, trägt rv-Folge[k mod n] desselben Blocks; der Empfänger kombiniert und dekodiert einmal nach der n-ten Sendung (so gemessen, LF:141-142); H = 2 an der BS, 1 am UE (S). Gemessen: Stufe 10 mit n = 2 8,51 dB statt 15,62 dB, Stufe 14 (Ncb 8192) 13,55 statt 22,52 dB (LF:117-118, 146, 150). Bei gleichem Durchsatz ist eine niedrigere Stufe etwa gleichwertig (Stufe 8 mit 216 B: 12,63 dB, LT:12; Bedingungen nicht gleich, S); B1 bringt also Reichweite unter Stufe 0 und prüft den Zusatzredundanz-Pfad auf der Funkstrecke. QPSK 1/5 mit n = 2/4 ist nicht gemessen (offen).
**Echte Wiederholung nur bei NACK** braucht Rückkanal und Umordnung: asynchrone Prozesse liefern Blöcke außer der Reihe, die alte MAC setzt Fragmente aber der Reihe nach zusammen (`seqNr`/`fragNr`, `H/mac/mac_messages.h:85-86`). Empfehlung: mit Stufe C (Töne T1/T2, Steuerwort mit HARQ/NDI/RV, PE:72-75, 89-104), keine Zwischenlösung über MAC-Nachrichten. Kosten B1: +4 RAMB36 (H = 2) + größere Decoderspeicher (LA:80: ≈ 10 RAMB36 für RV0+RV2, S).

## 3. Stufe C „neues Steuerprotokoll“ – was sich durch 44 Träger / 520 Zellen ändert

| Nr. | PE (40 Träger, 468 Zellen) | richtig mit 44 Trägern |
|---|---|---|
| 1 | 468 Datenzellen, größte TBS 420 B = 3 360 bit (PE:3, 87) | 520; 433 B = 3 464 bit ≤ 3 824 → CRC16 bleibt |
| 2 | SE = 36 Datenzellen + 4 Piloten = 72 Bit (PE:46) | 40 + 4 = 80 QPSK-Bit |
| 3 | AL1/2/4 = 36/72/144 Zellen, Raten 1/2, 1/4, 1/8 (PE:83) | 40/80/160 Zellen, Raten 36/80, 36/160, 36/320; Schwellen [R1] neu rechnen (offen) |
| 4 | Tonsymbole je 40 Töne, SR-Töne 8–39 = 32 UE (PE:14, 91, 93, 175) | 44 Töne, SR 8–43 = 36 UE; Tonpegel −3,5 + 10·lg 44 = +12,9 dB statt +12,5 (L, PE:96) |
| 5 | Systemblock 9 × 36 = 324 Zellen (PE:41, 109) | 360 |
| 6 | Sondierung 20 Werte (PE:206) | 22 gerade Träger |
| 7 | Daten 14 508 je Rahmen und Richtung, Steuerung DL 1 476 / UL 944 (PE:203-206) | 31·520 = 16 120; DL 8·4·40 + 360 = 1 640 (9,23 %, gleich), UL 16·44 + 8·22 + 160 = 1 040 (6,06 %) (L) |
| 8 | BS-Puffer 8 × 468 × 8 × 6 bit = 180 kbit (PE:137) | 8 × 8 192 × 9 bit = 590 kbit = 16 RAMB36 (LF:161) |
| 9 | S10 aus `stufenleiter.txt` (504 Zellen, ideal) (PE:152) | 10-%-Spalte von LT:4-18 (−1,22 … 23,04 dB, geschätzter Kanal) |
| 10 | robusteste Datenstufe −2,44 dB (PE:16, 30) | −0,31 dB bei 1 % (LT:4), mit Nachführung −1,86 dB (NF:6) → AL4 (−3,3 dB) 1,4–3,0 dB vor der Datenstufe statt 0,9 dB |
| 11 | Dekodierlast UE 0,79 Mbit/s (PE:208) | 4·3 464 bit/17 ms = 0,815 Mbit/s (L) |
| 12 | SE0–SE3 schätzen aus dem REF in DL 4 (PE:40) | 340 Abtastwerte > Ringpuffer 256 (SA:206): Y der SE-Symbole im Zellpuffer vorhalten |

**Widerspruch Zugriffsanfrage:** PE:110 legt 34 bit in 144 Zellen (UL-SF0 53–56, PE:44) mit Kanalschätzung aus S1. S1 belegt die 40 Bins −20 … +19 einschließlich Bin 0 (L, `F/rtl/rom/s1_sign.hex`), das NG-Raster −22 … −1, +1 … +22: für ±21, ±22 und +20 gibt es keine Schätzung, und 144 = 4 × 36 passt nur zu 40 Trägern. **Vorschlag:** RA-Burst UL-SF0 49 PTT, 50–52 S0a/S0b/S1 (Erkennung und `rach_timing` unverändert), 53 NG_REF, 54–57 Anfrage in 4 × 40 = 160 Zellen, 58 PTT-Ende; passt ins RA-Fenster ab Symbol 48 (ARCH:474, 510). Ablage, Kanal und Rauschen schätzt `ng_ref_est` wie im Datenschlitz; mit REF auch vor den SE fallen `hnap_chest` und `hnap_eq_track` weg (SA:185). Verworfen: S1 auf 44 Träger (neues Sync-ROM, Akquisition neu nachzuweisen, ARCH:874).

## 4. Neuer Baum und Reihenfolge für Stufe A

**Ort** `/home/kevin/claude-ralph/hnap/fpga_ng/` neben `fpga/`; Platz 37 GB frei (`df -h /` am 2026-11-27), `F/ref` 697 MB.
```
rsync -a --exclude=build/ --exclude=build_native/ --exclude=obj/ --exclude=obj_dir/ --exclude=.run_all/ --exclude='*.gch' \
      --exclude=/scratch/ --exclude=/ref/ --exclude=/rtl/rom/.Xil/ --exclude=/tb/ap56/ \
      /home/kevin/claude-ralph/hnap/fpga/ /home/kevin/claude-ralph/hnap/fpga_ng/
ln -s ../fpga/ref /home/kevin/claude-ralph/hnap/fpga_ng/ref      # Vektoren und C-Harness (ref/build), nur lesen
```
- `fpga_ng/rtl` bleibt bytegleich zu `F/rtl` (prüfbar mit `sha256sum`); alle neuen und geänderten Module liegen nur in `N/rtl` als `ng_*.v` (SA:20), ihre ROMs in `N/rtl/rom`. Die Testbench-Makefiles rechnen relativ zum Baum (`FPGA := $(HERE)/../..`, z. B. `F/tb/ap40/Makefile:11-12`), die Kopie läuft also ohne Pfadänderung.
- Geändert im neuen Baum: `board/hnap_top_bd.v` (instanziiert `ng_top`), `board/scripts/build_hw.tcl` (+ `N/rtl/*.v`, `N/rtl/rom/*.hex` als „Memory File“, sonst ROM = 0, ARCH:730-732), `tb/ap41/run_ap41.py` (`quellen.sha256` mit `N/rtl`), `tools/gen_roms.py`, `sw/{pl_tbs.c, phy_pl_bs.c, phy_pl_ue.c, pl_common.c, phy_pl.h, hnap_pl_main.c, Makefile}`, `docs/ARCHITEKTUR.md` §8; `ng_regs.yaml` liegt in `N/rtl`.
- Läufe: `N/tb/<paket>` mit `make all`, gestartet über `fpga_ng/tb/run_all.sh -d /home/kevin/claude-ralph/hnap/ng/tb <paket>` (`run_all.sh:4,38-42`; Speichergrenze `hnap.slice` `:24-33`); neue Läufe mit höchstens 6 Compilern, danach Baureste löschen (`/home/kevin/claude-ralph/hnap/CLAUDE.md`).

| Nr. | Schritt | braucht | Nachweis |
|---|---|---|---|
| A0 | Baum anlegen; ap00, ap01, ap31 im neuen Baum | – | Kopie läuft |
| A1 | Festkomma-Sendemodell in `N/sim`: Bytes → `ng_ldpc_enc`-Modell → Zellen s20.8 → REF/Piloten → IFFT s27.8 → W1 → G33 → s16 | `ldpc_fest.py`, `schlitz.py` | Vektoren je Stufe; EVM auch des alten Formats durch G33 |
| A2 | Generatoren: `symtab_ng1`, QAM 38.211, REF-/Pilottafel, G33, `ng_regs.yaml` | A1 | ap01/ap13-NG |
| A3 | `ng_ldpc_enc` | `ng_ldpc_rom` | ✓ (`N/tb/ldpc_enc/ergebnis.txt:5`) |
| A4 | `ng_cellmap`, `ng_mapper`, `ng_ofdm_tx`, `ng_txlp`, `ng_tx_coder`, `ng_tx_ctl`, `ng_tx_top` | A1–A3 | `tx_schlitz` bitgenau gegen A1; ap20–22-NG |
| A5 | Register TX-Teil, `ng_core`/`ng_top` mit altem Empfänger, Software TX-Teil + Prüfmuster, Board-Bau | A4 | **M1:** Funkversuch DL, `iqcap` am UE (RXRING 8192 Werte, ARCH:938), offline dekodiert |
| A6 | Festkomma-Empfangsmodell (SA §3, §7 Nr. 1–3, 7) | `schlitz.py`, `ldpc_fest.py` | Vektoren, Schwellenverlust gegen Gleitkomma |
| A7 | `ng_ldpc_dec` | `ng_ldpc_rom`, LF | `N/tb/ldpc_dec` bitgenau gegen `ldpc_fest.py` |
| A8 | `ng_ref_est`, `ng_wiener`, `ng_eq`, `ng_demap_ml`, `ng_softbuf`, `ng_rxq_pack` | A6 | Einzelprüfstände bitgenau |
| A9 | `ng_rx_slot`, `ng_slotctl`, `ng_slotctl_bs`, `ng_rx_chain` | A7, A8 | ap27/ap28-NG |
| A10 | `ng_core`/`ng_top` vollständig, Register RX-Teil | A5, A9 | ap31-NG, ap40-NG (15 Stufen, beide Richtungen) |
| A11 | Software Empfang (`0xA6`, Index-Tafel, `mac_ue`-Kopie) | A10 | ap50-NG, ap53 |
| A12 | Board-Bau mit Timing und Belegung | A10 | ap41/ap42-NG |
| A13 | **M2:** Kabel, dann Funk BS ↔ UE nach dem Vorgehen von AP-60/61 (PLAN:750-776) | A11, A12 | Ping über TAP, `CNT_CRC_*_DATA` |

Parallel möglich: A1/A6 (Modell) neben A3/A7 (LDPC-RTL); A8 erst nach A6. Bauen/Simulieren immer nur ein Agent.

## 5. Risiken und offene Entscheidungen (mit Empfehlung)

1. **Zwei Empfangspfade nebeneinander** (Fläche 49 %, Timing +0,338 ns bleibt, SA:190). Empfehlung: Regeln für die neuen Module aus SA:191-192 (DSP voll registriert, OOC-Ziel WNS ≥ +1,5 ns); erst nach Stufe C Altmodule entfernen.
2. **Festkomma-Empfangsmodell fehlt;** bei QPSK 1/5 sind ≈ 1,5 dB Schätzverlust unerklärt (SA:144, 150). Empfehlung: A6 vor A8; M1 braucht es nicht.
3. **G33 und W1 am alten Format:** EVM ist nur für das NG-Format gerechnet (−36,8 dB, SA:135); die Impulsantwort (33 Werte) ist länger als die Schutzzeit (4). Präambel und Steuerkanäle liegen mit Bins −20 … +19 im Durchlass bis 90 kHz = 22,5 Träger (L; SA:131). Empfehlung: in A1 messen; W1 nicht an Präambeln.
4. **Index → Stufe und MTU** (§1.7). Empfehlung: Tafel mit Index 0 → Stufe 2.
5. **Alte DL-Pilot-PN** läuft frei (Reset nur bei S0A, ARCH:595); NG-Symbole verbrauchen sie nicht mehr. Sender und Empfänger lesen dieselbe Tafel, das UE zählt nur verarbeitete Pilotsymbole (`hnap_ctx_ram.v:15`). Empfehlung: in ap40-NG gezielt prüfen.
6. **`NUM_MCS_SCHEMES` im HNAP-Baum.** Empfehlung: `mac_ue.c`-Kopie im Build (§1.6), HNAP-Baum unberührt.
7. **Vorwissen nur Δθ** in Stufe A; Kanal- und Rauschmittelung bringt bei QPSK 1/5 bis 1,55 dB (NF:6, A gegen fkb). Empfehlung: nach M2 als eigener Schritt mit `ng_ctx_ram` 16 × 128 Worte (+1 RAMB36, S).
8. **Decoderspeicher für Stufe B** (Ncb 8192). Empfehlung: Adressbreiten in A7 für B auslegen, Speicher erst in B bestücken.
9. **RXQ-Format:** `0xA6` mit 5 Kopfworten statt Umdeutung von `0xA5`. Empfehlung: `0xA6` (Steuerkanäle bleiben auswertbar).
10. **Schalter `win_en`/`txlp_en` mit Reset 0** sind eine Falle wie `RATE_SHIFT` (ARCH:1349-1350). Empfehlung: Pflichtschritt in `pl_init_common`, Anzeige in `hnapctl status`.
11. **`fpga_ng/ref` als Symlink** auf den eingefrorenen Baum: ob ein Prüfskript dort schreibt, ist nicht geklärt. Empfehlung: vor dem ersten Lauf ap22 die Zeitstempel unter `F/ref` vergleichen; sonst kopieren (697 MB).
12. **REF und NG-Piloten in leeren DL-Schlitzen senden** (wie heute die Piloten, ARCH:821). Empfehlung: ja; Voraussetzung für spätere Kanalmittelung am UE (SA:160).
13. **Offen:** Schwellen der Steuerworte mit 40/80/160 Zellen (§3 Nr. 3); Gewinn der Bündelung bei QPSK 1/5; Laufzeit von G33 + `hnap_rate_tx` am Gerät (`LAT_LOOP` erst dort messbar, ARCH:400).
