#!/usr/bin/env bash
# run_aph1.sh - Abnahme AP-H1 (PLAN §3 "AP-H1 Erweiterung des Referenz-Harness").
# Exit-Code = Zahl der nicht erfüllten Kriterien. Messwerte: build/criteria.txt
#
#   K1  alle 238 bestehenden SHA-256-Summen unverändert (abgelegte Dateien UND Neuerzeugung mit dem erweiterten Harness)
#   K2  HNAP-Arbeitsbäume unverändert (git status --short leer)
#   K3  neue Sätze bei zweitem Lauf bitgleich (Neuerzeugung gegen ref/vectors_ext/SHA256SUMS)
#   K4  inject mit dl_mix/r0_rxin_i12.txt: 59/59 Slots CRC-richtig
#   K5  Stressvektoren: vit_model bytegleich zu fec_decode_soft für alle Blöcke (>= 2000 je Blockgröße, 9 Größen)
#   K6  Testbench: gen_vectors_ext.sh mit Selbsttests, alle bestanden
#   L1..L6  Lieferumfang der sechs Inhaltspunkte vorhanden (Dateien/Zähler)
set -uo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
REF="$ROOT/ref"; HNAP="$(cd "$ROOT/.." && pwd)/HNAP4PlutoSDR"
BLD="$HERE/build"; mkdir -p "$BLD"
CRIT="$BLD/criteria.txt"; : > "$CRIT"
NFAIL=0
crit() {  # crit <Name> <0|1 erfüllt> <Messwert>
  if [ "$2" = 1 ]; then echo "ERFUELLT        $1: $3" | tee -a "$CRIT"
  else NFAIL=$((NFAIL + 1)); echo "NICHT ERFUELLT  $1: $3" | tee -a "$CRIT"; fi
}
kv() { awk -v k="$2" '$1==k{print $2; f=1} END{if(!f) print "FEHLT"}' "$1"; }

# ---- Harness bauen (Zielort wie build_ref.sh) ---------------------------------------------------------------
if make -C "$REF/harness" HNAP="$HNAP" PREFIX="$REF/prefix" OUT="$REF/build/harness" > "$BLD/harness_make.log" 2>&1; then
  w=$(grep -c 'hnap_vecdump\.c:[0-9]*:[0-9]*: warning' "$BLD/harness_make.log")
  crit "K0 Harness baut" "$([ "$w" = 0 ] && echo 1 || echo 0)" "make Exit 0, $w Warnungen in hnap_vecdump.c"
else
  crit "K0 Harness baut" 0 "make fehlgeschlagen, siehe $BLD/harness_make.log"; echo "Abbruch"; exit "$NFAIL"
fi
X="$REF/build/harness/hnap_vecdump"

# ---- K1: 238 Summen ------------------------------------------------------------------------------------------
n_sum=$(wc -l < "$REF/vectors/SHA256SUMS"); n_txt=$(find "$REF/vectors" -name '*.txt' | wc -l)
if (cd "$REF/vectors" && sha256sum -c --quiet SHA256SUMS > "$BLD/k1_stored.log" 2>&1) && [ "$n_sum" = 238 ] && [ "$n_txt" = 238 ]; then ok=1; else ok=0; fi
crit "K1a abgelegte Basisvektoren" "$ok" "$n_sum Summen, $n_txt Dateien, sha256sum -c: $([ -s "$BLD/k1_stored.log" ] && echo Abweichungen || echo 0 Abweichungen)"
rm -rf "$BLD/base_regen"
"$REF/gen_vectors.sh" "$REF/build" "$BLD/base_regen" > "$BLD/k1_regen.log" 2>&1; rc=$?
nd=$(diff <(sort -k2 "$BLD/base_regen/SHA256SUMS" 2>/dev/null) <(sort -k2 "$REF/vectors/SHA256SUMS") | grep -c '^[<>]')
nr=$(wc -l < "$BLD/base_regen/SHA256SUMS" 2>/dev/null || echo 0)
crit "K1b Neuerzeugung der Basisvektoren mit erweitertem Harness" "$([ "$rc" = 0 ] && [ "$nd" = 0 ] && [ "$nr" = 238 ] && echo 1 || echo 0)" \
     "gen_vectors.sh Exit $rc, $nr Summen, $nd abweichende Zeilen gegen ref/vectors/SHA256SUMS"
cp "$BLD/base_regen/SHA256SUMS" "$BLD/base_regen.SHA256SUMS" 2>/dev/null; rm -rf "$BLD/base_regen"

# ---- K2: HNAP-Arbeitsbäume -----------------------------------------------------------------------------------
tot=0; msg=""
for d in "$HNAP" "$HNAP/liquid-dsp" "$HNAP/libfec"; do
  c=$(git -C "$d" status --short 2>/dev/null | wc -l); h=$(git -C "$d" rev-parse --short HEAD 2>/dev/null || echo "?")
  tot=$((tot + c)); msg="$msg $(basename "$d")@$h:$c"
done
crit "K2 HNAP-Arbeitsbäume unverändert" "$([ "$tot" = 0 ] && echo 1 || echo 0)" "git status --short, geänderte Einträge:$msg"

# ---- K3/K6: neue Sätze, zweiter Lauf -------------------------------------------------------------------------
if [ ! -f "$REF/vectors_ext/SHA256SUMS" ]; then
  echo "ref/vectors_ext fehlt - erster Lauf erzeugt es"; "$REF/gen_vectors_ext.sh" "$REF/build" "$REF/vectors_ext" > "$BLD/ext_run1.log" 2>&1
fi
n_ext=$(wc -l < "$REF/vectors_ext/SHA256SUMS"); n_ext_txt=$(find "$REF/vectors_ext" -name '*.txt' | wc -l)
if (cd "$REF/vectors_ext" && sha256sum -c --quiet SHA256SUMS > "$BLD/k3_stored.log" 2>&1) && [ "$n_ext" = "$n_ext_txt" ]; then ok=1; else ok=0; fi
crit "K3a abgelegte Sätze ref/vectors_ext" "$ok" "$n_ext Summen, $n_ext_txt Dateien, sha256sum -c: $([ -s "$BLD/k3_stored.log" ] && echo Abweichungen || echo 0 Abweichungen)"
R2="$BLD/ext_run2"; rm -rf "$R2"
"$REF/gen_vectors_ext.sh" "$REF/build" "$R2" > "$BLD/ext_run2.log" 2>&1; rc=$?
cp "$R2/selftest.log" "$BLD/selftest.log" 2>/dev/null
npass=$(grep -c '^PASS' "$BLD/selftest.log" 2>/dev/null); npass=${npass:-0}; nfl=$(grep -c '^FAIL' "$BLD/selftest.log" 2>/dev/null); nfl=${nfl:-0}
crit "K6 gen_vectors_ext.sh mit Selbsttests" "$([ "$rc" = 0 ] && [ "$nfl" = 0 ] && [ "$npass" -ge 200 ] && echo 1 || echo 0)" "Exit $rc, $npass bestanden, $nfl fehlgeschlagen"
nd=$(diff "$R2/SHA256SUMS" "$REF/vectors_ext/SHA256SUMS" 2>/dev/null | grep -c '^[<>]'); nr=$(wc -l < "$R2/SHA256SUMS" 2>/dev/null || echo 0)
crit "K3b zweiter Lauf bitgleich" "$([ "$nd" = 0 ] && [ "$nr" = "$n_ext" ] && [ "$nr" -gt 0 ] && echo 1 || echo 0)" "$nr Dateien neu erzeugt, $nd abweichende Summen gegen ref/vectors_ext/SHA256SUMS"

# ---- K4: inject 59/59 ----------------------------------------------------------------------------------------
S="$R2/inj_dl_mix/summary.txt"
okc=$(kv "$S" inject_slots_crc_ok); flc=$(kv "$S" inject_slots_crc_fail); exc=$(kv "$S" inject_slots_expected_after_sf0); mm=$(kv "$S" inject_slots_payload_mismatch)
nl=$(grep -c '^sf=.* crc_ok=1 payload_match=1$' "$R2/inj_dl_mix/r5_result.txt" 2>/dev/null); nl=${nl:-0}
crit "K4 inject dl_mix/r0_rxin_i12.txt" "$([ "$okc" = 59 ] && [ "$flc" = 0 ] && [ "$exc" = 59 ] && [ "$mm" = 0 ] && [ "$nl" = 59 ] && echo 1 || echo 0)" \
     "$okc/$exc Slots CRC-richtig, $flc CRC-Fehler, $mm Nutzdaten-Abweichungen, $nl Ergebniszeilen crc_ok=1 payload_match=1"

# ---- K5: Viterbi-Stress --------------------------------------------------------------------------------------
S="$R2/vitstress/summary.txt"
mis=$(kv "$S" vit_total_model_mismatch); blk=$(kv "$S" vit_total_blocks); be=$(kv "$S" vit_total_biterr_lib); bits=$(kv "$S" vit_total_bits)
minblk=999999; for n in mcs0 mcs1 mcs2 mcs3 mcs4 mcs5 mcs6 ctrl3 ctrl6; do b=$(kv "$S" "vit_${n}_blocks"); [ "$b" != FEHLT ] && [ "$b" -lt "$minblk" ] && minblk=$b; [ "$b" = FEHLT ] && minblk=0; done
nrec=$(grep -c '^#' "$R2/vitstress/vit_mcs5_in_soft.txt" 2>/dev/null); nrec=${nrec:-0}
crit "K5 vit_model bytegleich zu fec_decode_soft" "$([ "$mis" = 0 ] && [ "$minblk" -ge 2000 ] && [ "$blk" = 18000 ] && [ "$nrec" -ge 2000 ] && echo 1 || echo 0)" \
     "$mis abweichende von $blk Blöcken (9 Blockgrößen, min. $minblk je Größe); Restbitfehler der Bibliothek $be von $bits Bit"

# ---- Lieferumfang --------------------------------------------------------------------------------------------
have() { for f in "$@"; do [ -s "$R2/$f" ] || { echo "$f"; return 1; }; done; return 0; }
m=$(have inj_dl_mix/r4_dec_bytes.txt inj_dl_mix/i5_channels.txt inj_bs_loop_mcs0/b4_bs_dec_bytes.txt inj_bs_loop_mcs0/i5_channels.txt inj_bs_loop_mcs6/i5_channels.txt) && ok=1 || ok=0
crit "L1 Modus inject (UE und BS, Kanäle + CRC)" "$ok" "UE dl_mix: $(kv "$R2/inj_dl_mix/summary.txt" inject_slots_crc_ok) Slots/$(kv "$R2/inj_dl_mix/summary.txt" inject_dlctrl_crc_ok) DLCTRL/$(kv "$R2/inj_dl_mix/summary.txt" inject_syncinfo_crc_ok) Sync-Info CRC-ok; BS loop_mcs0: $(kv "$R2/inj_bs_loop_mcs0/summary.txt" inject_channels_crc_ok) Kanäle ok/$(kv "$R2/inj_bs_loop_mcs0/summary.txt" inject_channels_crc_fail) Fehler; BS loop_mcs6: $(kv "$R2/inj_bs_loop_mcs6/summary.txt" inject_channels_crc_ok)/$(kv "$R2/inj_bs_loop_mcs6/summary.txt" inject_channels_crc_fail) $m"
nch=$(ls -d "$R2"/dlch_mcs[0-6]_cfo[pn] 2>/dev/null | wc -l); okall=1; tot_ok=0; tot_sent=0
for d in "$R2"/dlch_mcs[0-6]_cfo[pn]; do a=$(kv "$d/summary.txt" loopback_slots_ok); b=$(kv "$d/summary.txt" loopback_slots_sent_after_sf0); tot_ok=$((tot_ok + a)); tot_sent=$((tot_sent + b)); done
crit "L2 Kanal für dl/loop (Verzögerung, CFO, Pegel, AWGN)" "$([ "$nch" = 14 ] && [ -s "$R2/dlch_mix/r0_rxin_i12.txt" ] && [ -s "$R2/loop_mcs6_ch/b0_bs_rxin_i12.txt" ] && echo 1 || echo 0)" \
     "$nch Sätze dlch_mcs*_cfo[pn] (CFO ±0,04 rad/Abtastwert, SNR 30 dB, Verzögerung 17): C-Referenz $tot_ok/$tot_sent Slots richtig; dlch_mix $(kv "$R2/dlch_mix/summary.txt" loopback_slots_ok)/$(kv "$R2/dlch_mix/summary.txt" loopback_slots_sent_after_sf0); loop_mcs6_ch BS ok/fail $(kv "$R2/loop_mcs6_ch/summary.txt" bs_user2_chan_rx_succ)/$(kv "$R2/loop_mcs6_ch/summary.txt" bs_user2_chan_rx_fail)"
Q="$R2/inj_dl_mix/q0_sync_events.txt"
nd=$(grep -c 'ev=detect .* tau_hat=' "$Q"); nb=$(grep -c 'ev=s0b .* tau=.* t0=.* nu_hat=' "$Q"); na=$(grep -c 'ev=s1 .* acq=1' "$Q"); ns=$(grep -c 'ev=sym pilot=1 .* p0=.* p1=.* gain=.* dtheta=' "$Q")
ng=$(grep -c '^#' "$R2/inj_dl_mix/q2_sync_G.txt"); nr=$(grep -c '^#' "$R2/inj_dl_mix/q3_sync_R.txt")
crit "L3 Dump der ofdmframesync-Zwischenwerte" "$([ "$nd" -ge 2 ] && [ "$nb" -ge 2 ] && [ "$na" -ge 2 ] && [ "$ns" -ge 100 ] && [ "$ng" = "$na" ] && [ "$nr" = "$na" ] && echo 1 || echo 0)" \
     "inj_dl_mix: $nd Detektionen (t0, tau), $nb S0b-Auswertungen (tau, nu_hat), $na Akquisitionen mit G/R ($ng/$nr Datensätze), $ns Pilot-Symbole (p0, p1, Gain, NCO)"
crit "L4 Viterbi-Stressvektoren" "$([ "$nrec" -ge 2000 ] && echo 1 || echo 0)" "9 Blockgrößen x $minblk Blöcke, je Größe msg/in_soft/out_bytes"
okd=1; for q in qpsk qam16 qam64 qam256; do [ "$(kv "$R2/demap/summary.txt" "dem_${q}_points")" = 400000 ] || okd=0; done
nl=$(grep -vc '^#' "$R2/demap/dem_qam256_llr.txt" 2>/dev/null); nl=${nl:-0}
crit "L5 Demapper-Vektoren" "$([ "$okd" = 1 ] && [ "$nl" = 3200000 ] && echo 1 || echo 0)" "4 Modulationen x 400000 Punkte (256-QAM: $nl Softbits)"
rt=$(grep -o 'rach_timing=[0-9-]*' "$R2/loop_mcs0_ta/events.txt" | head -1)
m=$(have loop_mcs0_ext/bs_s7_time_i16.txt loop_mcs0_ext/ue_s7_time_i16.txt loop_mcs0_ext/ue_s2_fecout_bytes.txt loop_mcs0_ext/bs_s3_intlv_bytes.txt loop_mcs6_ext/ue_s6_ifft_in.txt) && ok=1 || ok=0
[ "$rt" = "rach_timing=10" ] || ok=0
crit "L6 loop: TX-Stufen, Kanal<->Slot, Lauf mit rach_timing != 0" "$ok" "loop_mcs0_ext/loop_mcs6_ext mit bs_s0..s7/ue_s0..s7; loop_mcs0_ta: $rt, BS ok/fail $(kv "$R2/loop_mcs0_ta/summary.txt" bs_user2_chan_rx_succ)/$(kv "$R2/loop_mcs0_ta/summary.txt" bs_user2_chan_rx_fail), UE ok/fail $(kv "$R2/loop_mcs0_ta/summary.txt" ue_chan_rx_succ)/$(kv "$R2/loop_mcs0_ta/summary.txt" ue_chan_rx_fail) $m"

# ---- Aufräumen: die Kopie des zweiten Laufs ist ~0,5 GB groß -------------------------------------------------
mkdir -p "$BLD/run2_summaries"
for d in "$R2"/*/; do [ -f "$d/summary.txt" ] && cp "$d/summary.txt" "$BLD/run2_summaries/$(basename "$d").summary.txt"; done
cp "$R2/SHA256SUMS" "$BLD/ext_run2.SHA256SUMS" 2>/dev/null
[ "${KEEP_RUN2:-0}" = 1 ] || rm -rf "$R2"

echo "AP-H1: $(grep -c '^ERFUELLT' "$CRIT") Kriterien erfüllt, $NFAIL nicht erfüllt" | tee -a "$CRIT"
exit "$NFAIL"
