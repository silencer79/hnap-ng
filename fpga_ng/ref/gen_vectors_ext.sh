#!/usr/bin/env bash
# gen_vectors_ext.sh - AP-H1: erzeugt die erweiterten Vektorsätze unter vectors_ext/ und prüft sie mit Selbsttests.
#   Aufruf: ./gen_vectors_ext.sh [build-dir] [ext-dir] [base-vectors-dir]     (Default: build  vectors_ext  vectors)
#           ./gen_vectors_ext.sh per <out-dir> [nseeds] [build-dir]           zusätzliche Kanal-Sätze für PER-Messungen
#   Exit-Code = Zahl der fehlgeschlagenen Selbsttests. Protokoll: <ext-dir>/selftest.log
#   Die Basisvektoren (vectors/) werden nur gelesen. Format der neuen Dateien: ../docs/abweichungen/aph1.md
set -uo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
REF="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHK="python3 $REF/harness/check_ext.py"
MCS_ALL="0 1 2 3 4 5 6"

if [ "${1:-}" = "per" ]; then
  # Kanal-Sätze für Paketfehlerraten (PLAN AP-M3): je MCS und CFO-Vorzeichen nseeds Läufe à 63 Subframes
  # (241 Datenslots nach Subframe 0 je Lauf; 5 Läufe = 1205 Slots). Nur r0/r4/r5/s1-Bytes/dl_assign/cfg/summary.
  OUT="$(mkdir -p "${2:?out-dir fehlt}" && cd "$2" && pwd)"; NS="${3:-5}"; B="${4:-$REF/build}"
  X="$B/harness/hnap_vecdump"; cd "$OUT"
  for m in $MCS_ALL; do for sgn in p n; do for k in $(seq 1 "$NS"); do
    c=0.04; [ $sgn = n ] && c=-0.04
    d="per_mcs${m}_cfo${sgn}_s$k"; rm -rf "$d"
    "$X" dl "$d" --mcs "$m" --nsf 63 --seed "$((0x1234ABCD + 7919 * k))" --chseed "$((0x0C0FFEE1 + 104729 * k))" \
         --delay 17 --cfo "$c" --snr 30 --lean | grep loopback
  done; done; done
  ( find . -type f -name '*.txt' | sort | xargs sha256sum ) > SHA256SUMS
  exit 0
fi

B="${1:-$REF/build}"; V="${2:-$REF/vectors_ext}"; BASE="${3:-$REF/vectors}"
X="$B/harness/hnap_vecdump"
[ -x "$X" ] || { echo "Harness $X fehlt (./build_ref.sh)"; exit 99; }
[ -f "$BASE/SHA256SUMS" ] || { echo "Basisvektoren $BASE fehlen (./gen_vectors.sh)"; exit 99; }
mkdir -p "$V"; V="$(cd "$V" && pwd)"; BASE="$(cd "$BASE" && pwd)"
cd "$V"
rm -rf inj_dl_mix inj_dl_mcs[0-6] inj_bs_loop_mcs[06] dlch_mix dlch_mcs[0-6]_cfo[pn] loop_mcs[06]_ext loop_mcs0_ta loop_mcs6_ch \
       synctest vitstress demap tmp_selftest SHA256SUMS selftest.log
T="$V/tmp_selftest"; mkdir -p "$T"
LOG="$V/selftest.log"; : > "$LOG"
NFAIL=0; NTEST=0
t() {   # t <Name> <Kommando...> : Selbsttest, Ausgabe ins Protokoll
  local name="$1"; shift; NTEST=$((NTEST + 1))
  if out="$("$@" 2>&1)"; then echo "PASS $name: $(echo "$out" | tail -1)" >> "$LOG"
  else NFAIL=$((NFAIL + 1)); echo "FAIL $name: $(echo "$out" | tail -1)" | tee -a "$LOG"; fi
}
run() { "$X" "$@" > "$T/run.log" 2>&1 || { NFAIL=$((NFAIL + 1)); echo "FAIL Lauf: hnap_vecdump $* (Exit $?)" | tee -a "$LOG"; tail -3 "$T/run.log" | tee -a "$LOG"; }; }

# ---- 1. inject (UE): Basis-r0 in phy_ue_do_rx einspeisen, mit Zwischenwert-Dump ----------------------------
for s in mix $MCS_ALL; do
  [ "$s" = mix ] && n=dl_mix || n=dl_mcs$s
  run inject "inj_$n" --in "$BASE/$n/r0_rxin_i12.txt" --assign "$BASE/$n/dl_assign.txt" --expect "$BASE/$n/s1_fecin_bytes.txt" --syncdump
  for f in r1_rxfreq r4_dec_bytes r5_result; do t "inj_$n/$f identisch zu Basis" cmp "inj_$n/$f.txt" "$BASE/$n/$f.txt"; done
  t "inj_$n/r2 gleich bis auf ungeschriebene Softbits" $CHK softtail "inj_$n/r2_llr.txt" "$BASE/$n/r2_llr.txt"
  t "inj_$n/r3 gleich bis auf ungeschriebene Softbits" $CHK softcnt "inj_$n/r3_fecin_soft.txt" "$BASE/$n/r3_fecin_soft.txt"
  t "inj_$n/r2 ungeschriebene Softbits = 127" $CHK tail127 "inj_$n/r2_llr.txt"
  t "inj_$n kein CRC-Fehler" $CHK kv "inj_$n/summary.txt" inject_slots_crc_fail eq 0
  t "inj_$n kein Nutzdaten-Unterschied" $CHK kv "inj_$n/summary.txt" inject_slots_payload_mismatch eq 0
done
t "inj_dl_mix 59 Slots CRC-richtig" $CHK kv inj_dl_mix/summary.txt inject_slots_crc_ok eq 59
t "inj_dl_mix 59 Slots erwartet" $CHK kv inj_dl_mix/summary.txt inject_slots_expected_after_sf0 eq 59
for m in $MCS_ALL; do t "inj_dl_mcs$m 4 Slots CRC-richtig" $CHK kv "inj_dl_mcs$m/summary.txt" inject_slots_crc_ok eq 4; done
# Zwischenwert-Dump ist rückwirkungsfrei: dl-Loopback mit --syncdump liefert dieselben Ereignisse wie inject
run dl "$T/dl_mix_sd" --mcs mix --nsf 16 --syncdump
for f in q0_sync_events q1_sync_s1fft q2_sync_G q3_sync_R; do t "dl --syncdump/$f identisch zu inj_dl_mix" cmp "$T/dl_mix_sd/$f.txt" "inj_dl_mix/$f.txt"; done
for f in $(cd "$BASE/dl_mix" && ls); do
  case $f in r2_llr.txt) t "dl --syncdump/$f" $CHK softtail "$T/dl_mix_sd/$f" "$BASE/dl_mix/$f";;
             r3_fecin_soft.txt) t "dl --syncdump/$f" $CHK softcnt "$T/dl_mix_sd/$f" "$BASE/dl_mix/$f";;
             *) t "dl --syncdump/$f identisch zu Basis" cmp "$T/dl_mix_sd/$f" "$BASE/dl_mix/$f";; esac
done
rm -rf "$T/dl_mix_sd"

# ---- 2. inject (BS): Basis-b0 in phy_bs_rx_symbol einspeisen -----------------------------------------------
for m in 0 6; do
  run inject "inj_bs_loop_mcs$m" --side bs --in "$BASE/loop_mcs$m/b0_bs_rxin_i12.txt" --mcs "$m" --syncdump
  for f in b0_bs_rxin_i12 b1_bs_rxfreq b4_bs_dec_bytes; do t "inj_bs_loop_mcs$m/$f identisch zu Basis" cmp "inj_bs_loop_mcs$m/$f.txt" "$BASE/loop_mcs$m/$f.txt"; done
  t "inj_bs_loop_mcs$m/b2" $CHK softtail "inj_bs_loop_mcs$m/b2_bs_llr.txt" "$BASE/loop_mcs$m/b2_bs_llr.txt"
  t "inj_bs_loop_mcs$m/b3" $CHK softcnt "inj_bs_loop_mcs$m/b3_bs_fecin_soft.txt" "$BASE/loop_mcs$m/b3_bs_fecin_soft.txt"
  t "inj_bs_loop_mcs$m kein CRC-Fehler" $CHK kv "inj_bs_loop_mcs$m/summary.txt" inject_channels_crc_fail eq 0
  t "inj_bs_loop_mcs$m Association Request dekodiert" $CHK kv "inj_bs_loop_mcs$m/summary.txt" inject_rach_crc_ok eq 1
  t "inj_bs_loop_mcs$m Kanalzahl wie Basis" $CHK kv "inj_bs_loop_mcs$m/summary.txt" inject_ulslot_crc_ok eq \
      "$(awk '$1=="bs_user2_chan_rx_succ"{print $2}' "$BASE/loop_mcs$m/summary.txt" | awk -v c="$(awk '$1=="inject_ulctrl_crc_ok"{print $2}' "inj_bs_loop_mcs$m/summary.txt")" '{print $1-c}')"
done

# ---- 3. Kanal im dl-Modus -----------------------------------------------------------------------------------
run dl dlch_mix --mcs mix --nsf 16 --delay 23 --cfo 0.02 --gain 0.5 --snr 35 --syncdump
t "dlch_mix TX-Stufen prüfbar (check_vectors.py)" python3 "$REF/harness/check_vectors.py" dlch_mix
for f in s1_fecin_bytes s4_modsym s6_ifft_in s7_time_i16; do t "dlch_mix/$f identisch zu Basis dl_mix (TX unabhängig vom Kanal)" cmp "dlch_mix/$f.txt" "$BASE/dl_mix/$f.txt"; done
t "dlch_mix r0 ungleich Basis (Kanal wirkt)" bash -c "! cmp -s dlch_mix/r0_rxin_i12.txt '$BASE/dl_mix/r0_rxin_i12.txt'"
t "dlch_mix rx_offset = Verzögerung" $CHK grepc dlch_mix/r5_result.txt '^sync acquired .* rx_offset=23 ' ge 1
for m in $MCS_ALL; do for sgn in p n; do
  c=0.04; [ $sgn = n ] && c=-0.04
  d="dlch_mcs${m}_cfo$sgn"
  run dl "$d" --mcs "$m" --nsf 63 --delay 17 --cfo "$c" --snr 30 --lean --syncdump
  run inject "$T/inj" --in "$d/r0_rxin_i12.txt" --assign "$d/dl_assign.txt" --expect "$d/s1_fecin_bytes.txt" --delay 17
  t "$d inject = Loopback (r4)" cmp "$T/inj/r4_dec_bytes.txt" "$d/r4_dec_bytes.txt"
  t "$d inject = Loopback (r5)" cmp "$T/inj/r5_result.txt" "$d/r5_result.txt"
  t "$d 241 Slots gesendet" $CHK kv "$d/summary.txt" loopback_slots_sent_after_sf0 eq 241
  t "$d keine Übersteuerung" $CHK kv "$d/summary.txt" channel_clipped_components eq 0
  rm -rf "$T/inj"
done; done

# ---- 4. loop --ext: TX-Stufen, Kanal<->Slot; ein Lauf mit rach_timing != 0 ----------------------------------
for m in 0 6; do
  d="loop_mcs${m}_ext"
  run loop "$d" --mcs "$m" --nsf 48 --ext --syncdump
  t "$d/events identisch zu Basis" cmp "$d/events.txt" "$BASE/loop_mcs$m/events.txt"
  for f in b0_bs_rxin_i12 b1_bs_rxfreq b4_bs_dec_bytes u1_ue_fecin_bytes d1_bs_fecin_bytes; do t "$d/$f Daten identisch zu Basis" $CHK data "$d/$f.txt" "$BASE/loop_mcs$m/$f.txt"; done
  t "$d/b2" $CHK softtail "$d/b2_bs_llr.txt" "$BASE/loop_mcs$m/b2_bs_llr.txt"
  t "$d/b3" $CHK softcnt "$d/b3_bs_fecin_soft.txt" "$BASE/loop_mcs$m/b3_bs_fecin_soft.txt"
  t "$d Kopfzeilen b4 tragen kind=" bash -c "! grep '^#' $d/b4_bs_dec_bytes.txt | grep -v -q 'kind=\(ulslot\|ulctrl\|rach\) '"
  t "$d Kopfzeilen a4 tragen kind=" bash -c "! grep '^#' $d/a4_ue_dec_bytes.txt | grep -v -q 'kind=\(dlslot\|dlctrl\|syncinfo\) '"
  t "$d Kopfzeilen u1 tragen kind=" bash -c "! grep '^#' $d/u1_ue_fecin_bytes.txt | grep -v -q 'kind=\(ulslot\|ulctrl\|rach\) '"
  t "$d Kopfzeilen d1 tragen kind=" bash -c "! grep '^#' $d/d1_bs_fecin_bytes.txt | grep -v -q 'kind=\(dlslot\|dlctrl\|syncinfo\) '"
  t "$d BS-TX: ein Symbol je Durchlauf" $CHK grepc "$d/bs_s7_time_i16.txt" '^#' eq 3072
  t "$d TX-Stufen UE vorhanden" $CHK grepc "$d/ue_s4_modsym.txt" '^# .*kind=ulslot' ge 10
done
run loop loop_mcs0_ta --mcs 0 --nsf 48 --ext --syncdump --delay 5
t "loop_mcs0_ta rach_timing = 10" $CHK grepc loop_mcs0_ta/events.txt 'BS RACH preamble detected: rach_timing=10$' eq 1
t "loop_mcs0_ta UE assoziiert" $CHK kv loop_mcs0_ta/summary.txt ue_associated eq 1
t "loop_mcs0_ta Timing-Advance 10" $CHK kv loop_mcs0_ta/summary.txt ue_timing_advance eq 10
t "loop_mcs0_ta BS ohne CRC-Fehler" $CHK kv loop_mcs0_ta/summary.txt bs_user2_chan_rx_fail eq 0
t "loop_mcs0_ta UE ohne CRC-Fehler" $CHK kv loop_mcs0_ta/summary.txt ue_chan_rx_fail eq 0
run inject "$T/injbs" --side bs --in loop_mcs0_ta/b0_bs_rxin_i12.txt --mcs 0
t "loop_mcs0_ta inject(bs) = Schleife (b4)" $CHK data "$T/injbs/b4_bs_dec_bytes.txt" loop_mcs0_ta/b4_bs_dec_bytes.txt
t "loop_mcs0_ta inject(bs) rach_timing" $CHK kv "$T/injbs/summary.txt" bs_user2_timingadvance eq 10
rm -rf "$T/injbs"
run loop loop_mcs6_ch --mcs 6 --nsf 48 --ext --syncdump --delay 3 --cfo 0.01 --gain 0.5 --snr 35
t "loop_mcs6_ch rach_timing != 0" $CHK grepc loop_mcs6_ch/events.txt 'BS RACH preamble detected: rach_timing=[1-9]' eq 1
t "loop_mcs6_ch UE assoziiert" $CHK kv loop_mcs6_ch/summary.txt ue_associated eq 1

# ---- 5. ofdmframesync allein, Viterbi-Stress, Demapper ------------------------------------------------------
run synctest synctest
t "synctest 990 Läufe (330 x 3)" $CHK kv synctest/summary.txt synctest_v012_runs eq 990
t "synctest Index wie erwartet (D04 §4.8)" $CHK kv synctest/summary.txt synctest_v012_failed eq 0
t "synctest SEEK-Raster-Läufe" $CHK kv synctest/summary.txt synctest_v3_runs eq 64
t "synctest 16 S1-Fehlversuche je SEEK-Raster-Lauf" $CHK grepc synctest/q0_sync_events.txt 'ev=s1 try=16 acq=0 .* reset=1' ge 64
run vitstress vitstress
t "vitstress vit_model bytegleich" $CHK kv vitstress/summary.txt vit_total_model_mismatch eq 0
t "vitstress 18000 Blöcke" $CHK kv vitstress/summary.txt vit_total_blocks eq 18000
for n in mcs0 mcs1 mcs2 mcs3 mcs4 mcs5 mcs6 ctrl3 ctrl6; do
  t "vitstress vit_$n >= 2000 Blöcke" $CHK kv vitstress/summary.txt "vit_${n}_blocks" ge 2000
  t "vitstress vit_$n nicht trivial (Blöcke mit Restfehlern)" $CHK kv vitstress/summary.txt "vit_${n}_blocks_with_biterr" ge 1000
done
run demap demap
for q in qpsk qam16 qam64 qam256; do t "demap $q 400000 Punkte" $CHK kv demap/summary.txt "dem_${q}_points" eq 400000; done

for q in $(find . -name q0_sync_events.txt | sort); do t "${q#./} nachgerechnete Werte konsistent" $CHK synccons "$q"; done
t "kein kind=unknown in den Kopfzeilen" bash -c "! grep -rl --include='*.txt' 'kind=unknown' . | grep -q ."
rm -rf "$T"
( find . -type f -name '*.txt' | sort | xargs sha256sum ) > SHA256SUMS
echo "Selbsttests: $NTEST, fehlgeschlagen: $NFAIL" | tee -a "$LOG"
echo "Vektoren (ext): $(du -sh . | cut -f1), $(wc -l < SHA256SUMS) Dateien in $V"
exit "$NFAIL"
