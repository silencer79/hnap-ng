# 09 – Native C-Referenz, Testläufe und Vektor-Dump-Harness

Stand: 2026-11-23 · Host: Ubuntu 24.04.5 LTS, x86_64, gcc 13.3.0, cmake 3.28.3, autoconf 2.71, Python 3.12.3 / numpy 1.26.4

Dieses Dokument beschreibt, wie die HNAP4PlutoSDR-C-Referenz (inkl. HNAP-Fork von liquid-dsp und libfec)
**ohne sudo** nativ gebaut wird, was `test_mac` und `test_cfo_estimation` liefern, und wie der eigene
Vektor-Dump-Harness Referenzvektoren für die spätere HDL-Verifikation erzeugt.

Pfad-Konventionen in diesem Dokument:

| Kürzel | Pfad |
|---|---|
| `HNAP/` | `/home/kevin/claude-ralph/hnap/HNAP4PlutoSDR/` |
| `LQ/` | `HNAP/liquid-dsp/` (Submodul, HNAP-Fork, Commit `a255462`) |
| `FEC/` | `HNAP/libfec/` (Submodul, Commit `b870f83`) |
| `REF/` | `/home/kevin/claude-ralph/hnap/fpga/ref/` |

Belege sind als `Datei:Zeile` angegeben. Aussagen, die *gemessen* (aus Läufen/Vektoren abgelesen) statt
aus dem Code gelesen sind, sind als **(gemessen)** markiert. Nicht Belegtes steht in Abschnitt 11 als OFFEN.

---

## 1. Kurzfassung – was funktioniert, was nicht

| Punkt | Status |
|---|---|
| libfec (Submodul-Kopie) per CMake in `REF/prefix` | funktioniert |
| libconfig 1.7.3 aus GitHub-Release-Tarball in `REF/prefix` (auf dem Host nicht installiert) | funktioniert |
| liquid-dsp (HNAP-Fork) mit libfec in `REF/prefix`, Variante *portable* (interne FFT, kein SIMD) | funktioniert |
| liquid-dsp Variante *native* (FFTW3f + SSE4-Dotprod) in `REF/prefix_native` | funktioniert (nur zum Vergleich) |
| HNAP `test_mac`, `test_cfo_estimation` per CMake, HNAP-Quellen unverändert | funktioniert (nur `-fcommon` nötig) |
| `test_mac` für MCS 0…6, je 15 SNR-Punkte × 75000 Subframes | gelaufen; fehlerfrei bis auf MCS 5 (Fehlerboden durch HNAP-Fehler, Abschnitt 5.5) |
| `test_cfo_estimation` (8 SNR-Punkte × 8000 Subframes) | gelaufen, Ergebnisse in Abschnitt 6 |
| Harness `hnap_vecdump`: BS-TX (DL) mit allen Zwischenstufen | funktioniert, 8 Vektorsätze |
| Harness: UE-TX (UL-Datenslots, ULCTRL) und RACH (Association Request) | funktioniert, 2 Vektorsätze |
| Harness: DL-Loopback BS-TX → UE-RX (Sync, Entzerrung, Demod, Viterbi) mit RX-Zwischenstufen | funktioniert, alle Slots CRC-ok |
| Unabhängiges Python-Modell der Sendekette (`check_vectors.py`), 0 Abweichungen | funktioniert |
| Harness: geschlossene Schleife BS ↔ UE mit echtem MAC (Sync, RACH, Assoziierung, UL/DL-Daten) und BS-RX-Zwischenstufen | funktioniert, 2 Vektorsätze, 0 CRC-Fehler |
| RX-Vektoren unter Kanaleinfluss (Mehrweg, CFO, Rauschen, Timing-Versatz) | **nicht umgesetzt** (OFFEN, Abschnitt 11) |
| Bit-exakte Reproduzierbarkeit der **RX**-Gleitkommawerte über liquid-Build-Varianten | **nicht gegeben** (Abschnitt 9.4) |
| Build für das ARM-Ziel (Pluto/LibreSDR) | nicht Gegenstand; Unterschiede in Abschnitt 4.6 |

Die HNAP-Arbeitsbäume (`HNAP/`, `LQ/`, `FEC/`) wurden nicht verändert (`git status --short` in allen dreien leer,
geprüft nach allen Läufen).

---

## 2. Verzeichnisstruktur unter `REF/`

```
ref/
├── build_ref.sh          reproduzierbarer Gesamt-Build (Abschnitt 3)
├── gen_vectors.sh        erzeugt + prüft alle Beispielvektoren (Abschnitt 8)
├── src/                  Arbeitskopien der Submodule (ohne .git) + libconfig
│   ├── libfec/  liquid-dsp/  liquid-dsp_native/  libconfig-1.7.3/
│   └── dl/libconfig-1.7.3.tar.gz
├── prefix/               Installations-Prefix Variante "portable"  (include/, lib/)
├── prefix_native/        dito Variante "native" (FFTW + SIMD)
├── build/                hnap/{test_mac,test_cfo_estimation}, harness/hnap_vecdump, libfec/, libconfig/
├── build_native/         dito für "native"
├── harness/              hnap_vecdump.c, Makefile, check_vectors.py   (eigene Dateien)
├── vectors/              Beispielvektoren (38 MB, 238 Dateien + SHA256SUMS)
├── run/                  Laufverzeichnisse test_mac_mcs0…6/, test_cfo/, run_test_mac.sh, summarize_test_mac.py
└── logs/                 Build-Logs aller Schritte
```

Die Verzeichnisse `REF/liquid_dump/` und `REF/phy_common_dump/` stammen aus anderen Arbeitspaketen
(Docs 01/04) und gehören nicht zu diesem Build; `build_ref.sh clean` fasst sie nicht an.

---

## 3. Build

### 3.1 Ausgangslage auf dem Host

- Keine der drei Bibliotheken ist systemweit installiert: `pkg-config --modversion libconfig` schlägt fehl,
  `/usr/include/libconfig.h`, `/usr/include/liquid/`, `/usr/include/fec.h` existieren nicht **(gemessen)**.
- FFTW3f **ist** installiert (`/usr/include/fftw3.h`, `/usr/lib/x86_64-linux-gnu/libfftw3f.so`) – relevant,
  weil liquid sie sonst automatisch benutzt (Abschnitt 4.3).
- Im `PATH` steht `/opt/Xilinx/Vitis/2022.2/tps/lnx64/cmake-3.3.2/bin` **vor** `/usr/bin`; dieses cmake startet
  nicht (`libidn.so.11` fehlt). `build_ref.sh` setzt deshalb `PATH=/usr/bin:/bin`.

### 3.2 Ein-Kommando-Build

```bash
cd /home/kevin/claude-ralph/hnap/fpga/ref
./build_ref.sh                          # Variante "portable" -> prefix/, build/      (ca. 13 s auf 24 Kernen)
LIQUID_VARIANT=native ./build_ref.sh    # optional: FFTW+SIMD  -> prefix_native/, build_native/
./build_ref.sh clean                    # src-Kopien, prefix*, build* löschen (Tarball in src/dl bleibt)
```

Das Skript ist inkrementell (jeder Schritt wird übersprungen, wenn sein Ergebnis im Prefix liegt) und
schreibt alle Ausgaben nach `REF/logs/`. Reproduzierbarkeit geprüft: `./build_ref.sh clean && ./build_ref.sh &&
./gen_vectors.sh` liefert bitgleiche Vektoren (alle 238 SHA-256-Summen unverändert) **(gemessen)**.

### 3.3 Die Schritte im Einzelnen (exakte Kommandos aus `build_ref.sh`)

`$HNAP`, `$SRC=REF/src`, `$PREFIX=REF/prefix`, `$BUILD=REF/build`.

**(1) Quellkopien** – Submodule ohne `.git` kopieren, damit die Arbeitsbäume sauber bleiben
(liquid baut in-tree, sein `makefile.in` kennt kein VPATH):

```bash
for m in libfec liquid-dsp; do
  mkdir -p $SRC/$m; (cd $HNAP/$m && tar cf - --exclude=.git .) | (cd $SRC/$m && tar xf -)
done
```

**(2) libfec** – der Fork bringt ein `CMakeLists.txt` mit (`FEC/CMakeLists.txt`, 170 Zeilen); für x86_64 wählt es
`viterbi27_sse2.c cpu_mode_x86_64.c` (`FEC/CMakeLists.txt:70-72`):

```bash
cmake -S $SRC/libfec -B $BUILD/libfec -DCMAKE_INSTALL_PREFIX=$PREFIX -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_SHARED_LIBS=ON -DCMAKE_POLICY_VERSION_MINIMUM=3.5
make -C $BUILD/libfec -j$(nproc) && make -C $BUILD/libfec install      # -> libfec.so.3, fec.h
```

**(3) libconfig 1.7.3** – gleiche Version wie im ADI-Buildroot (`/home/kevin/Original/ADI/buildroot/package/libconfig/libconfig.mk:7`),
SHA-256 `545166d6cac037744381d1e9cc5a5405094e7bfad16a411699bcff40bbb31ee7` (stimmt mit `libconfig.hash` dort überein):

```bash
curl -fsSL -o $SRC/dl/libconfig-1.7.3.tar.gz \
     https://github.com/hyperrealm/libconfig/releases/download/v1.7.3/libconfig-1.7.3.tar.gz
tar xzf $SRC/dl/libconfig-1.7.3.tar.gz -C $SRC
mkdir -p $BUILD/libconfig && cd $BUILD/libconfig
$SRC/libconfig-1.7.3/configure --prefix=$PREFIX --disable-cxx --disable-examples --disable-tests \
     --disable-doc --enable-static --disable-shared
make -j$(nproc) && make install                                           # -> libconfig.a, libconfig.h
```

**(4) liquid-dsp (HNAP-Fork)** – muss libfec finden, sonst gibt es keine Faltungscodes
(`LQ/configure.ac:110-116`, `LQ/include/liquid.internal.h:42`, `LQ/src/fec/src/fec_conv.c:287-298`):

```bash
cd $SRC/liquid-dsp
./bootstrap.sh                                           # aclocal; autoconf; autoheader
./configure --prefix=$PREFIX --enable-fftoverride --enable-simdoverride \
     CPPFLAGS="-I$PREFIX/include" LDFLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib"
make -j$(nproc) && make install                          # -> libliquid.so/.a, liquid/liquid.h
```

Kontrolle (`REF/logs/liquid_config_summary.txt`): `HAVE_FEC_H 1`, `HAVE_LIBFEC 1`, `LIQUID_FFTOVERRIDE 1`,
`LIQUID_SIMDOVERRIDE 1`. `ldd prefix/lib/libliquid.so` zeigt nur `libfec.so.3`, `libm`, `libc` (kein FFTW).

**(5) HNAP-Targets** – Quellen unverändert, nur Flags:

```bash
cmake -S $HNAP -B $BUILD/hnap -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 \
      -DCMAKE_C_FLAGS="-fcommon -I$PREFIX/include" \
      -DCMAKE_EXE_LINKER_FLAGS="-L$PREFIX/lib -Wl,-rpath,$PREFIX/lib"
make -C $BUILD/hnap -j$(nproc) test_mac test_cfo_estimation
```

`test_mac` wird mit `USE_SIM SIM_LOG_BER SIM_LOG_DELAY` übersetzt (`HNAP/CMakeLists.txt:39-42`),
`test_cfo_estimation` mit `USE_SIM` (`HNAP/CMakeLists.txt:61-64`). Die Targets `basestation`, `client`,
`client-calib` brauchen `libiio` (`HNAP/CMakeLists.txt:45-58`) und werden nicht gebaut.

**(6) Harness** – `make -C REF/harness HNAP=… PREFIX=… OUT=$BUILD/harness` (Abschnitt 7).

---

## 4. Stolpersteine

### 4.1 `-fcommon` ist zwingend

`HNAP/src/phy/phy_config.h:78-113` *definiert* 18 globale Variablen (`dl_lo`, `ul_lo`, `nfft`, `cp_len`,
`samplerate`, `subcarrier_alloc`, `num_data_sc`, `num_pilot_sc`, `pilot_symbols_per_slot`, `pilot_symbols`,
`coarse_cfo_filt_param`, `agc_*`, `log_*`, `*_logfile`) tentativ im Header. Seit gcc 10 ist `-fno-common`
Default; ohne `-fcommon` bricht der Link von `test_mac` mit 126 „multiple definition“-Fehlern ab
(18 Variablen × 7 weitere Objektdateien) **(gemessen)**. Für HDL-Arbeit irrelevant, aber jedes Programm,
das HNAP-Quellen einbindet (auch der Harness), braucht das Flag.

### 4.2 Defektes cmake im PATH

Siehe 3.1. Symptom: `cmake: error while loading shared libraries: libidn.so.11`. Abhilfe: `/usr/bin/cmake`
bzw. `PATH=/usr/bin:/bin`.

### 4.3 liquid nimmt automatisch FFTW und SIMD – Reproduzierbarkeit

- FFT: `LQ/include/liquid.internal.h:762-767` schaltet `FFT_PLAN/FFT_CREATE_PLAN/FFT_EXECUTE` auf FFTW um, sobald
  `HAVE_FFTW3_H` gesetzt und `LIQUID_FFTOVERRIDE` nicht definiert ist; `ofdmframegen` benutzt genau diese Makros
  (`LQ/src/multichannel/src/ofdmframegen.c:138,307,342`). Die Präambeln S0/S1 werden dagegen immer mit liquids
  eigener `fft_run` erzeugt (`LQ/src/multichannel/src/ofdmframe.common.c:94,161`).
- SIMD: ohne `--enable-simdoverride` wählt `configure` auf x86 SSE-Dotprodukte (`LQ/configure.ac:140-185`).
- Deshalb ist die **Referenzvariante „portable“** mit `--enable-fftoverride --enable-simdoverride` gebaut.
  Die Auswirkung der Variante ist in Abschnitt 9.4 vermessen.

### 4.4 In-tree-Build von liquid und `ar r`

Eine zweite Variante darf nicht aus einem schon gebauten liquid-Baum kopiert werden: `libliquid.a` wird mit
`ar r` ergänzt, die alten Objekte (z. B. `sumsq.o`) bleiben drin und kollidieren mit `sumsq.mmx.o`
(„multiple definition of `liquid_sumsqf`“) **(gemessen, erster Versuch)**. `build_ref.sh` kopiert deshalb
jede Variante frisch aus dem Submodul.

### 4.5 libfec meldet sich auf stdout

Jeder Prozess gibt beim ersten Viterbi-Aufruf `SIMD CPU detect: x86 Streaming SIMD Extensions 2 (SSE2)` aus –
libfec wird auf x86_64 mit dem SSE2-Viterbi gebaut (`FEC/CMakeLists.txt:70-72`), unabhängig von der
liquid-Variante. Der Viterbi-**Decoder** der Referenz ist also SSE2-Code; der **Encoder** liegt in liquid
(`LQ/src/fec/src/fec_conv.c:79-132`) und ist reines C.

### 4.6 Unterschiede zum ARM-Zielbuild (nicht nachgebaut)

- Das Firmware-Skript baut libfec und liquid per `./configure arm --host=arm-linux-gnueabihf …`
  (`HNAP/config-firmware.sh:43,57`) und entfernt `rpl_malloc/rpl_realloc` aus `config.h`
  (`HNAP/config-firmware.sh:60-63`); nativ tritt das Problem nicht auf (in `config.h` steht nur der Kommentar).
- Für ARM setzt liquid `ARCH_OPTION="-ffast-math -mcpu=cortex-a7 -mfloat-abi=hard -mfpu=neon-vfpv4"` und
  NEON-Dotprodukte (`LQ/configure.ac:207-213`). Gleitkomma-Ergebnisse des Zielsystems sind damit **nicht**
  bitgleich zu irgendeinem x86-Build; ob auf dem Pluto FFTW verwendet wird, hängt vom Sysroot ab (OFFEN).
- Im Nicht-Simulations-Build gelten `DL_UL_SHIFT_COMP_BS 9` / `DL_UL_SHIFT_COMP_UE 8` statt 0
  (`HNAP/src/phy/phy_config.h:64-71`), und `USE_RX_SLOT_THREAD` ist aktiv (`HNAP/src/phy/phy_config.h:23-29`).

### 4.7 `test_mac` erwartet ein Unterverzeichnis `sim/`

Die Delay-Dateien werden nach `sim/mac_{dl,ul}_delays_mcs<M>_snr<S>` geschrieben; fehlt `sim/`, schlägt `fopen`
still fehl (`HNAP/src/runtime/test_mac.c:302-315`). Außerdem ist `global_log_level = INFO`
(`HNAP/src/util/log.c:22`), d. h. pro Paket mehrere Zeilen: ungefiltert ca. 170 000 Zeilen je SNR-Punkt
(ca. 2,5 Mio. je Lauf) **(gemessen: 112 906 Zeilen für 50 000 Subframes)**.
`REF/run/run_test_mac.sh` legt `sim/` an und filtert die Paket-Zeilen weg.

---

## 5. `test_mac`

### 5.1 Was der Test tut (aus dem Code)

- Aufruf `test_mac [mcs]`; Default MCS 0 (`HNAP/src/runtime/test_mac.c:287-293`).
- Schleife über SNR 25…39 dB in 1-dB-Schritten, je `num_simulated_subframes = 75000` Subframes
  (`test_mac.c:295-299`, `HNAP/src/runtime/test.h:38`). Simulierte Zeit je SNR-Punkt:
  75000 × 64 × 68 / 256000 s = 1275 s.
- Kanal je Richtung (`HNAP/src/platform/platform_simulation.c:130-168`): AWGN (Rauschflur −100 dB, SNR-Parameter),
  18-Tap-Mehrweg „GSM typical urban 12 tap“, Frequenzversatz `cfo = 100` Hz (`test_mac.c:288`,
  `dphi = 2·3.1415·cfo/256000`), Startphase 0,5 rad.
- Nur der Client sendet Nutzdaten (`CLIENT_SEND_ENABLE 1`, `BS_SEND_ENABLE 0`, `test_mac.c:32-33`):
  alle >20 ms ein 62-Byte-Rahmen (`test_mac.c:28-30,102-126`). Die MCS wird ohne Signalisierung hart gesetzt
  (`test_mac.c:88-99`).
- BER-Zählung: UL in `phy_bs_proc_slot` (`HNAP/src/phy/phy_bs.c:349-355`), DL in `phy_ue_proc_slot` erst ab
  Subframe 50 und nur für zugewiesene Slots (`HNAP/src/phy/phy_ue.c:289-298`). Da die BS keine Nutzdaten sendet,
  bleibt „PHY UE: 0 bit rx“ – der Test misst faktisch nur die **Uplink**-BER.

### 5.2 Aufruf

```bash
cd /home/kevin/claude-ralph/hnap/fpga/ref/run && ./run_test_mac.sh     # MCS 0..6 parallel, je ca. 25-30 min
```

Ausgaben: `REF/run/test_mac_mcs<M>/out.log` (gefiltert), `time.txt`, `sim/mac_ul_delays_mcs<M>_snr<S>` (Binär, `int[75000]`).

### 5.3 Typischer Anfang der Ausgabe (MCS 0, SNR 25 dB)

```
SIMD CPU detect: x86 Streaming SIMD Extensions 2 (SSE2)
Starting simulation with SNR 25dB mcs0
[PHY UE] Got sync! cfo: 88.396Hz offset: 8 samps
[PHY BS] detected preamble of association request in (0 53)! offset 15. cfo 85.778 Hz
[MAC BS] add new user! rachuserid 10, new ID 2
[ 2 63][MAC UE] successfully associated! userid: 2
[Runtime] adapt tx offset. diff: 15 old txshift: 8
Processed 1000 subframes...
...
PHY BS: 8025776 bit rx, 0 biterrors
PHY UE: 0 bit rx, 0 biterrors
MAC UE channels received:fail 1:0
       bytes rx: 0 bytes tx: 501642
```

Lesart: Sync des UE im ersten Frame (Kanalverzögerung 8 Samples), RACH-Präambel in der BS erkannt bei
BS-RX-Zähler (Subframe 0, Symbol 53) mit 15 Samples Versatz (`HNAP/src/phy/phy_bs.c:579-583`), Zuteilung
`userid 2`, danach korrigiert der Client seinen TX-Zeitpunkt um diese 15 Samples (`test_mac.c:178-198`).

### 5.4 Ergebnisse

Alle 7 Läufe (MCS 0…6) sind vollständig durchgelaufen: je 15 SNR-Punkte × 75000 Subframes, Laufzeit je Prozess
23:48 … 25:47 min (parallel auf 7 Kernen), maximaler Speicher ca. 26 MB **(gemessen, `time.txt`)**. In jedem der
105 Teilläufe hat sich der Client genau einmal assoziiert, es gab keinen Verbindungsabbruch, keinen
DLCTRL-Dekodierfehler und keinen CRC8-Fehler auf dem ULCTRL. Auswertung mit `REF/run/summarize_test_mac.py`
(Rohdaten `REF/run/test_mac_mcs<M>/out.log`, Zusammenfassung `REF/run/test_mac_summary.md`).

**UL-Bitfehlerrate** (Bitfehler / empfangene Bits; „0“ = kein einziger Bitfehler im Teillauf) **(gemessen)**:

| MCS | 25 dB | 26 dB | 27 dB | 28 dB | 29 dB | 30 dB | 31 dB | 32 dB | 33 dB | 34 dB | 35 dB | 36 dB | 37 dB | 38 dB | 39 dB |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1.5e-07 | 0 | 0 | 0 | 0 | 0 | 1.5e-07 | 1.5e-07 | 3.1e-07 |
| 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 5 | 1.1e-04 | 1.0e-04 | 1.1e-04 | 1.1e-04 | 1.1e-04 | 1.1e-04 | 1.1e-04 | 1.1e-04 | 1.1e-04 | 1.0e-04 | 1.1e-04 | 1.0e-04 | 1.0e-04 | 1.1e-04 | 1.0e-04 |
| 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

**UL-Slots mit CRC16-Fehler in der BS / empfangene UL-Slots** **(gemessen)**:

| MCS | 25 dB | 26 dB | 27 dB | 28 dB | 29 dB | 30 dB | 31 dB | 32 dB | 33 dB | 34 dB | 35 dB | 36 dB | 37 dB | 38 dB | 39 dB |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 | 0/121419 |
| 1 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 1/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 1/60711 | 1/60711 | 2/60711 |
| 2 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 | 0/60712 |
| 3 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 | 0/60711 |
| 4 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 | 0/60709 |
| 5 | 2818/60708 | 2616/60709 | 2736/60706 | 2730/60709 | 2674/60709 | 2800/60708 | 2809/60701 | 2696/60709 | 2693/60708 | 2585/60707 | 2696/60709 | 2619/60708 | 2611/60702 | 2792/60709 | 2614/60706 |
| 6 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 | 0/60707 |

**Weitere Kennzahlen je MCS** (Summe über alle 15 SNR-Punkte) **(gemessen)**:

| MCS | SNR-Punkte | Bits gesamt | Bitfehler gesamt | UE „bytes tx“ je Lauf (min…max) | Netto-UL-Rate [kbit/s] | Assoziierungen | Verbindungsabbrüche | DLCTRL-Fehler UE | UE CRC-Fehler | ULCTRL CRC8-Fehler |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| 0 | 15 | 903357360 | 0 | 3764020…3764020 | 23.6 | 15 | 0 | 0 | 0 | 0 |
| 1 | 15 | 677534760 | 35 | 3764082…3764082 | 23.6 | 15 | 0 | 0 | 0 | 0 |
| 2 | 15 | 910680000 | 0 | 3764144…3764144 | 23.6 | 15 | 0 | 0 | 0 | 0 |
| 3 | 15 | 1362354840 | 0 | 3764082…3764082 | 23.6 | 15 | 0 | 0 | 0 | 0 |
| 4 | 15 | 1369595040 | 0 | 3763958…3763958 | 23.6 | 15 | 0 | 0 | 0 | 0 |
| 5 | 15 | 2054331648 | 218725 | 3763462…3763958 | 23.6 | 15 | 0 | 0 | 0 | 0 |
| 6 | 15 | 1828494840 | 0 | 3763834…3763834 | 23.6 | 15 | 0 | 0 | 0 | 0 |

**UL-MAC-Verzögerung** bei SNR 30 dB aus `sim/mac_ul_delays_mcs<M>_snr30` (`int[75000]`, Einheit OFDM-Symbole,
Zeitstempel-Logik `test_mac.c:121`, `HNAP/src/mac/mac_bs.c:305-310`; 1 Symbol = 68/256000 s = 0,265625 ms) **(gemessen)**:

| MCS | Pakete zugestellt | nicht zugestellt | Median [ms] | Mittel [ms] | 99 % [ms] | Max [ms] |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 60709 | 5 | 101,5 | 101,3 | 113,4 | 182,2 |
| 1 | 60711 | 3 | 60,3 | 67,4 | 161,5 | 178,5 |
| 2 | 60712 | 2 | 48,3 | 57,8 | 179,3 | 181,4 |
| 3 | 60711 | 3 | 66,4 | 68,7 | 115,3 | 178,2 |
| 4 | 60709 | 5 | 101,5 | 108,9 | 172,4 | 189,4 |
| 5 | 57908 | 2806 | 119,3 | 132,5 | 265,4 | 416,5 |
| 6 | 60707 | 7 | 125,4 | 128,3 | 203,5 | 208,2 |

(„nicht zugestellt“ enthält die am Laufende noch unterwegs befindlichen Pakete; bei MCS 5 zusätzlich die durch
CRC-Fehler verlorenen – es gibt keine Wiederholung auf MAC-Ebene.)

**Schlusszeilen des Programms** (Beispiel MCS 5, gekürzt): `biterr_ul(6,:) = [0.000000000000 … 0.00011… ];`
und `biterr_dl(6,:) = [0.000000000000 … -nan -nan … ];` – 50 Werte, Index = SNR in dB (`test_mac.c:318-332`).
`biterr_dl` ist für die simulierten SNR-Punkte `-nan` (0/0), weil keine DL-Bits gezählt werden.

### 5.5 Einordnung

1. **Durchsatz:** „bytes tx“ ≈ 3,764 MByte in 1275 s = 23,6 kbit/s ist die **angebotene Last** (ein 62-Byte-Rahmen
   alle 21 ms), nicht die Kapazität der Luftschnittstelle. `test_mac` liefert in dieser Form keine
   Kapazitätsmessung. MCS 0 braucht dafür 121 419 Slots, alle anderen MCS ca. 60 710 – der 62-Byte-Rahmen plus
   MAC-Kopf passt nicht in den 62-Byte-Transportblock von MCS 0 und wird auf zwei Slots fragmentiert
   (Schluss aus dem Verhältnis ≈ 2 : 1).
2. **SNR-Bereich:** 25…39 dB liegt für MCS 0–4 und 6 oberhalb des Wasserfallbereichs – trotz Mehrweg und 100 Hz
   CFO treten keine (MCS 1: vereinzelte) Fehler auf. Empfindlichkeitsgrenzen lassen sich aus diesem Test nicht
   ablesen; dafür müsste die SNR-Schleife in `test_mac.c:295` geändert werden (Quelländerung, nicht gemacht).
3. **MCS 5 hat einen SNR-unabhängigen Fehlerboden** (BER ≈ 1,0…1,1·10⁻⁴, 4,3…4,6 % der Slots mit CRC-Fehler).
   Ursache ist **nicht der Kanal, sondern die uninitialisierten Softbits** aus `phy_demod_soft`
   (`HNAP/src/phy/phy_common.c:184`, Abschnitt 7.3). Nachweis mit dem Harness im **idealen** Kanal (Modus `loop`,
   600 Subframes, `--noperturb`, Füllwert des `malloc`-Speichers über `MALLOC_PERTURB_` vorgegeben) **(gemessen)**:

   | MCS 5, Inhalt der nicht geschriebenen Softbits | BS: Kanäle ok / CRC-Fehler |
   |---|---:|
   | 127 (Erasure, Harness-Default) | 555 / 0 |
   | 90 bzw. 170 (schwache Werte) | 555 / 0 |
   | 0 (sichere „0“) | 487 / 65 |
   | 254 (sichere „1“) | 500 / 52 |
   | tatsächlicher Heap-Inhalt (ohne Vorgabe) | 527 / 28 (UE-Seite: 445 / 39) |

   Dieselbe Probe für MCS 0, 1, 2, 3, 4, 6 ergibt mit Füllwert 0, 254 und echtem Heap-Inhalt jeweils 0 Fehler.
   Erklärung über die Blocklängen: Bei MCS 5 sind die 4 verlorenen Bits echte Codebits am Blockende
   (282 Byte → 2262 Trellis-Schritte → exakt 3016 Codebits, keine Füllbits), und bei Rate 3/4 hängen die letzten
   Datenbits – dort steht der CRC16 – an ihnen. Bei MCS 3 sind es Füllbits (187 Byte → 2003 Codebits, auf 2008
   aufgefüllt), bei Rate 1/2 werden 2…8 Codebits irgendwo im Block gestört, was der Code verkraftet.
   **Für die HDL heißt das:** alle Symbole demodulieren (oder die letzten `bps` Softbits als Erasure einspeisen);
   der HDL-Empfänger ist dann bei MCS 5 *besser* als die C-Referenz, ein BER-Vergleich gegen `test_mac` ist für
   MCS 5 nicht aussagekräftig.
4. Die vereinzelten CRC-Fehler bei **MCS 1** (1–2 von 60 711 Slots in vier Teilläufen) passen zum selben
   Mechanismus (dort gehen 2 echte Codebits am Blockende verloren), sind aber **nicht** gesondert nachgewiesen
   (im idealen Kanal 0 Fehler in 558 Slots) – OFFEN.
5. Der Test prüft nur den **Uplink** (UE-TX → BS-RX). Der Downlink trägt hier nur DLCTRL, Sync und die
   Association Response („MAC UE channels received:fail 1:0“).

---

## 6. `test_cfo_estimation`

- Nur DL: BS sendet (ohne Nutzdaten), UE empfängt; SNR 5…40 dB in 5-dB-Schritten, je 8000 Subframes, `cfo = 0`
  (`HNAP/src/runtime/test_cfo_estimation.c:31,117-129`). Gleicher Kanal wie oben (Mehrweg + AWGN).
- Mit `log_cfo_flag = 1` schreibt der UE-Callback nach **jedem** empfangenen OFDM-Symbol den aktuellen
  `ofdmframesync_get_cfo()`-Wert als `float` (rad/Sample) an `cfo_est_snr<SS>.bin` an
  (`test_cfo_estimation.c:123-124`, `HNAP/src/phy/phy_ue.c:418-421`). Achtung: Anfüge-Modus – vor einem
  neuen Lauf die `.bin`-Dateien löschen.
- Lauf: `cd REF/run/test_cfo && ../../build/hnap/test_cfo_estimation` – 55 s, 8 Dateien à 1 991 804 Byte
  (497 951 Werte von 512 000 gesendeten Symbolen) **(gemessen)**.

Auswertung (erste 10 % verworfen; Umrechnung wie im HNAP-Log `cfo·samplerate/6.28`, `phy_ue.c:165`) **(gemessen)**:

| SNR [dB] | Mittelwert [Hz] | Std.-Abw. [Hz] | Min [Hz] | Max [Hz] |
|---:|---:|---:|---:|---:|
| 5  |  0,27 | 15,31 | −325,8 | 319,5 |
| 10 |  0,11 |  8,49 | −195,4 | 210,3 |
| 15 | −0,07 |  4,79 | −111,6 | 113,6 |
| 20 |  0,00 |  2,70 |  −56,6 |  52,0 |
| 25 |  0,00 |  1,58 |  −35,5 |  32,3 |
| 30 |  0,00 |  0,92 |  −17,9 |  17,3 |
| 35 | −0,01 |  0,64 |  −12,5 |  10,4 |
| 40 | −0,01 |  0,51 |   −7,1 |   5,3 |

Die Schätzung ist erwartungstreu (wahrer Versatz 0 Hz); die Streuung fällt mit dem SNR. Diese Zahlen sind
ein brauchbarer Sollwert für einen späteren HDL-CFO-Schätzer (gleiche Kanalparameter vorausgesetzt).

---

## 7. Vektor-Dump-Harness `hnap_vecdump`

Dateien: `REF/harness/hnap_vecdump.c`, `REF/harness/Makefile`, `REF/harness/check_vectors.py`.

### 7.1 Prinzip: abgreifen statt nachrechnen

Der Harness übersetzt die **unveränderten** HNAP-Quellen mit (`phy_common.c phy_config.c phy_bs.c phy_ue.c`,
alle `mac_*.c`, `tap_dev.c`, `platform_simulation.c`, `log.c`, `ringbuf.c`; Flags `-std=gnu11 -O2 -fcommon -DUSE_SIM`)
und linkt gegen `libliquid`/`libfec`/`libconfig` aus dem Prefix.

Die Zwischenstufen liegen im HNAP-Code nur als lokale `malloc`-Puffer vor (z. B. `enc_b`, `interleaved_b`,
`repacked_b` in `HNAP/src/phy/phy_bs.c:197-209`). Sie werden deshalb mit **GNU-ld `--wrap=<symbol>`** an den
liquid-Aufrufen abgegriffen, die HNAP selbst ausführt:

| gewrappte Funktion | liefert Stufe |
|---|---|
| `scramble_data` | Bytes vor dem Scrambler (nur DLCTRL, Sync-Info) |
| `fec_encode` | FEC-Eingang (= MAC-/Kanalbytes inkl. CRC) und FEC-Ausgang |
| `interleaver_encode` | Interleaver-Ausgang |
| `liquid_repack_bytes` | Modulationssymbol-Indizes |
| `ofdmframegen_writesymbol`, `…_nopilot` | Mapper-Ausgang `_x`, IFFT-Eingang `X`, Zeitbereich `_y` |
| `ofdmframegen_write_S0a/_S0b/_S1`, `ofdmframegen_reset` | Präambel-Symbole, PN-Reset-Zeitpunkt |
| `interleaver_decode_soft`, `fec_decode_soft`, `unscramble_data` | RX-Stufen im Loopback |

Der IFFT-Eingang `X` ist ein privates Feld von liquids `struct ofdmframegen_s`; der Harness liest es über einen
Struct-Spiegel, der der Definition in `LQ/src/multichannel/src/ofdmframegen.c:43-78` entspricht (ebenso
`struct interleaver_s`, `LQ/src/fec/src/interleaver.c:68-76`). **Wenn der liquid-Fork diese Structs ändert,
muss der Spiegel angepasst werden.**

### 7.2 Modi

```
hnap_vecdump tables <outdir>
hnap_vecdump dl     <outdir> [--mcs N|mix] [--nsf N] [--seed S] [--noloop] [--noperturb]
hnap_vecdump ul     <outdir> [--mcs N|mix] [--nsf N] [--seed S]
hnap_vecdump rach   <outdir>
hnap_vecdump loop   <outdir> [--mcs N] [--nsf N] [--seed S] [--noperturb]
```

Gemeinsam: `phy_config_default_64()` (64 Träger, CP 4, 256 kS/s; `HNAP/src/phy/phy_config.c:94-133`),
`srand(1)`, Nutzdaten aus einem eigenen xorshift32 (Default-Seed `0x1234ABCD`), `global_log_level = WARN`.

**`dl` – Basisstation sendet.** Kein MAC-Scheduler; der Harness ruft die PHY-Schnittstelle direkt in der
Reihenfolge des Schedulers auf (`HNAP/src/mac/mac_bs.c:556,581,628-632`): je Subframe `n`
1. für jeden benutzten Slot `lchan_create(tbs/8, CRC16)`, Zufallsbytes, `lchan_calc_crc`, `phy_map_dlslot(…, n%2, slot, userid, mcs)`;
2. `phy_assign_dlctrl_dd/ud/uc`, `phy_map_dlctrl`;
3. 64 × `phy_bs_write_symbol`.

Slot 3 bleibt in Subframe 0 jedes Frames frei (dort liegt die Sync-Sequenz, `mac_bs.c:526`,
`HNAP/src/phy/phy_bs.c:530-538`). `--mcs mix`: MCS = (4·n + slot) mod 7, zusätzlich in Subframe 4 Slot 2 ein
Broadcast-Slot (`userid 1`, MCS 0). `--mcs N`: alle Slots `userid 2` mit MCS N. Die UL-Zuweisungs-Nibbles im
DLCTRL (`ud`, `uc`) sind Zufallswerte 0…15.

**Loopback (Default an).** Die erzeugten Samples werden wie in `pluto.c` quantisiert (I16 → obere 12 Bit → `/2048.0`,
`HNAP/src/platform/pluto.c:219-220,264`) und symbolweise in einen echten `PhyUE` gespeist
(`phy_ue_do_rx`). `phy_ue->userid = 2`; `phy_ue->mcs_dl` wird vor jedem Symbol auf die MCS des laufenden Slots
gesetzt. Ein eigener MAC-Callback vergleicht jeden dekodierten Kanal bytegenau mit dem gesendeten.

**`ul` – assoziierter Client sendet.** Zustand, den sonst RX-Sync und Assoziierung herstellen, wird direkt gesetzt
(`tx_active = 1`, `tx_symbol = tx_subframe = 0`, `mac->is_associated = 1`, `userid = 2`; vgl.
`HNAP/src/phy/phy_ue.c:159-161`, `HNAP/src/mac/mac_ue.c:80-90`). Je Subframe `n` (jeweils bei `tx_symbol == 33`
des Vorgänger-Subframes, das entspricht dem Zeitpunkt nach DLCTRL-Empfang bei `DL_UL_SHIFT = 34`):
`phy_ue_reset_symbol_allocation`, dann `phy_map_ulslot` für die Slots und `phy_map_ulctrl` – gleiche Reihenfolge
wie `mac_ue_run_scheduler` (`mac_ue.c:209-277`). In Subframe 0 werden Slot 1 und 3 nicht belegt
(`mac_bs.c:490,603`); ULCTRL-Slot 0 in Subframe 1, ULCTRL-Slot 1 in Subframe 5 jedes Frames.

**`rach` – nicht assoziierter Client**, ein Subframe 0: PTT-Symbol, S0a, S0b, S1, Association Request
(`phy_ue.c:517-537`). `rachuserid = rand() % 16 = 7` nach `srand(1)`.

**`loop` – geschlossene Schleife mit echtem MAC.** Nachbau der Hauptschleife aus
`HNAP/src/runtime/test_mac.c:130-203` (BS-Scheduler bei `tx_symbol == 0`, `phy_bs_write_symbol`, UE-Erstsync
bzw. `phy_ue_do_rx` + `mac_ue_run_scheduler` nach DLCTRL, `phy_ue_write_symbol` mit `tx_shift`-Pufferlogik,
Timing-Advance-Anpassung bei `tx_symbol == 29`, `phy_bs_rx_symbol`), aber **ohne** `platform_simulation`-Kanal:
beide Richtungen werden nur auf 12 Bit quantisiert. Verkehr: alle >20 ms ein 62-Byte-Rahmen je Richtung
(xorshift-Daten), MCS hart gesetzt wie `test_mac.c:92-98`. Damit laufen Sync, RACH-Detektion in der BS,
Association Response, UL-Anforderung über ULCTRL und Datenslots in beiden Richtungen durch den echten Code;
gedumpt werden die **Empfangsstufen der BS** und die FEC-Eingänge beider Seiten.

**`tables`** – Konstanten für ROMs (Abschnitt 8.6).

### 7.3 Determinismus-Maßnahme `M_PERTURB`

`phy_demod_soft` bricht ab, bevor das letzte Symbol demoduliert ist (`HNAP/src/phy/phy_common.c:184`:
`if (*written_samps+bps >= num_llr) return;`). Die letzten `bps` Softbits des per `malloc` angelegten Puffers
(`phy_ue.c:268`, `phy_bs.c:327`) bleiben **uninitialisiert** und gehen so in Deinterleaver und Viterbi.
Nachweis **(gemessen)**: zwei Läufe mit `MALLOC_PERTURB_=165` bzw. `85` unterscheiden sich in `r2_llr.txt`
genau an den letzten `bps` Positionen jedes Datenslots (MCS 0: Index 1006–1007 von 1008; MCS 4: 3018–3023 von 3024;
MCS 5: 3012–3015 von 3016; MCS 6: 4024–4031 von 4032).

Damit die RX-Vektoren reproduzierbar sind, setzt der Harness `mallopt(M_PERTURB, 0x80)`: frisch allokierter
Speicher ist dann `0x7F = 127 = LIQUID_SOFTBIT_ERASURE` (`LQ/include/liquid.h:1030-1032`). Die betroffenen
Positionen stehen in den Vektoren also als **127 (Erasure)**. `--noperturb` schaltet das ab. Die TX-Vektoren sind
davon unabhängig (mit/ohne Perturb identisch, **gemessen**).

---

## 8. Vektoren und Format

### 8.1 Vorhandene Sätze (`REF/vectors/`, erzeugt mit `./gen_vectors.sh`)

| Verzeichnis | Inhalt | Subframes |
|---|---|---:|
| `tables/` | Konstanten/Tabellen | – |
| `dl_mix/` | BS-TX, MCS-Mix, 2 volle Frames (2× Sync, PN-Folge im eingeschwungenen Zustand), + UE-Loopback | 16 |
| `dl_mcs0/` … `dl_mcs6/` | BS-TX, eine MCS, Subframe 0 (mit Sync, Slot 3 leer) + Subframe 1 (4 Slots), + UE-Loopback | 2 |
| `ul_mix/` | UE-TX assoziiert, MCS-Mix, ULCTRL in sf 1/5/9/13 | 16 |
| `ul_rach/` | UE-TX Association Request | 1 |
| `loop_mcs0/`, `loop_mcs6/` | geschlossene Schleife BS ↔ UE mit MAC (MCS 0 bzw. 6): BS-RX-Stufen, Ereignisse | 48 |
| `SHA256SUMS` | Prüfsummen aller 238 `.txt` | |

### 8.2 Allgemeines Format

- Reine Textdateien. **Ein Wert (oder ein Paar/Tupel, durch Leerzeichen getrennt) pro Zeile.**
- Jeder Datensatz beginnt mit einer Kopfzeile `# key=value … len=N`, gefolgt von genau N Datenzeilen.
- Schlüssel: `sf` = laufender Subframe-Index seit Start (0-basiert; Subframe im Frame = `sf mod 8`,
  gerade/ungerade Puffer = `sf mod 2`), `sym` = OFDM-Symbol im Subframe (0…63), `kind` ∈
  {`dlslot`,`dlctrl`,`syncinfo`,`ulslot`,`ulctrl`,`rach`}, `slot`, `mcs`, `user`, `stage`, `type`, `pn_reset`.
- Bytes: zweistellig hex. Bits: `0`/`1`, **MSB des Bytes zuerst** (so verarbeitet sie der Encoder,
  `LQ/src/fec/src/fec_conv.c:96-99`). Symbolindizes und Softbits: dezimal.
- Komplexe Gleitkommawerte: `re im` mit `%.9e` (9 signifikante Stellen = verlustfreie Darstellung von `float`).
- Bin-Index `k` = FFT-Reihenfolge: `k = 0` DC, `k = 1…31` positive, `k = 32…63` negative Frequenzen (`k − 64`).
  Standardbelegung: Daten/Piloten auf `k = 0…19` und `k = 44…63`, Piloten auf `k ∈ {2,7,12,17,46,51,56,61}`,
  `k = 20…43` Null (`HNAP/src/phy/phy_config.c:101-121`; in `cfg.txt` als `subcarrier_alloc`, 0 = Null,
  1 = Pilot, 2 = Daten).

### 8.3 Dateien eines TX-Satzes (`dl_*`, `ul_*`)

| Datei | Zeileninhalt | Bedeutung / Abgriff |
|---|---|---|
| `cfg.txt` | `key wert…` | alle Parameter, `subcarrier_alloc[64]`, `pilot_symbols_tx[64]`, `pilot_symbols_rx[64]`, MCS-Tabelle |
| `dl_assign.txt` | `sf dd0..3 ud0..3 uc0..1 mcs0..3` | DL-/UL-Zuweisungen je Subframe (nur `dl`) |
| `ul_symbol_alloc.txt` | `sf sym alloc written` | `ul_symbol_alloc` vor dem Schreiben (0 NOT_USED, 1 DATA, 2 PTT_UP, 3 PTT_DOWN; `phy_config.h:74`), `written` = 0 wenn HNAP den TX-Puffer nicht beschrieben hat (nur `ul`/`rach`) |
| `s0_prescramble_bytes.txt` | hex-Byte | nur `dlctrl`/`syncinfo`: Bytes inkl. CRC8 **vor** `scramble_data` |
| `s1_fecin_bytes.txt`, `s1_fecin_bits.txt` | hex-Byte / Bit | Eingang `fec_encode`. Datenslots: Kanalbytes inkl. CRC16 („MAC-Nutzbits“). `dlctrl`/`syncinfo`: nach dem Scrambler |
| `s2_fecout_bytes.txt`, `s2_fecout_bits.txt` | hex-Byte / Bit | Ausgang `fec_encode` (inkl. 6 Tail-Bits, Punktierung, Null-Auffüllung auf Bytegrenze) |
| `s3_intlv_bytes.txt`, `s3_intlv_bits.txt` | hex-Byte / Bit | Ausgang `interleaver_encode`. **Nur** `dlslot`/`ulslot`; Steuerkanäle haben keinen Interleaver |
| `s4_modsym.txt` | dezimal | Ausgang `liquid_repack_bytes`: Symbolindex je Modulationssymbol (`bps` Bit, erstes Bit = MSB) |
| `s5_map_freq.txt` | `re im`, 64 je Symbol | Mapper-Ausgang `txdata_f[sf%2][sym][k]` **vor** Skalierung/Piloten; nur die Bins, die liquid liest (sonst 0) |
| `s6_ifft_in.txt` | `re im`, 64 je Symbol | tatsächlicher IFFT-Eingang `X[k]` (inkl. `g_data`, Piloten). Bei `S0a/S0b`: `S0[k]/√M_S0`, bei `S1`: `S1[k]/√M_S1` |
| `s7_time_f.txt` | `re im`, 68 je Symbol | Zeitbereich wie an die Plattform übergeben: Zeile 0…3 = CP, 4…67 = Nutzteil |
| `s7_time_i16.txt` | `I16 Q16 I12 Q12`, 68 je Symbol | `I16 = (int16_t)(8196.0·re)` exakt wie `pluto.c:219-220` (C-Cast, Abschneiden Richtung 0); `I12 = I16 >> 4` (arithmetisch) = die 12 Bit, die der AD9361-Kern nimmt (`/home/kevin/openwifi/openwifi-hw/adi-hdl/library/axi_ad9361/axi_ad9361_tx_channel.v:284`: `dma_data[15:4]`) |
| `summary.txt` | `key wert` | Selbsttests: IDFT-Kontrolle, Spitzenwert, mittlere Leistung, Übersteuerungen, Loopback-Ergebnis |

Reihenfolge: `s5…s7` streng chronologisch (`sf`, `sym`), ein Datensatz je OFDM-Symbol – auch für Null-Symbole.
`s0…s4` in Aufrufreihenfolge (je Subframe: Datenslots aufsteigend, dann `dlctrl`; `syncinfo` erscheint dort, wo es
erzeugt wird, nämlich beim Schreiben von Symbol 62 in Subframe 0). Zuordnung immer über die Kopfzeile.

`type` in `s5…s7`: `pilot` (`ofdmframegen_writesymbol`), `nopilot` (`…_nopilot`), `S0a`, `S0b`, `S1`,
`zero` (HNAP hat Nullen geschrieben), `unwritten` (HNAP hat den Puffer nicht angefasst, Abschnitt 10 Nr. 12).
`pn_reset=1`: vor diesem Symbol wurde `ofdmframegen_reset` aufgerufen (Pilot-PN auf Anfang).

### 8.4 RX-Dateien des Loopbacks (nur `dl_*`)

| Datei | Zeileninhalt | Bedeutung |
|---|---|---|
| `r0_rxin_i12.txt` | `I Q`, 68 je Symbol | Empfänger-Eingang als 12-Bit-Ganzzahlen (= `I12 Q12` des Senders); der UE sieht `I/2048.0` |
| `r1_rxfreq.txt` | `re im`, 64 je Symbol | `rxdata_f[rx_symbol][k]`: Ausgang von liquids `ofdmframesync` (entzerrt, FFT-Reihenfolge), wie ihn der Callback speichert (`phy_ue.c:361`). Kopf: `fed_sf/fed_sym` (eingespeistes Symbol) und `rx_subframe/rx_symbol` (Zähler des UE) |
| `r2_llr.txt` | 0…255 | je Datenslot: Softbits aus `phy_demod_soft` = Eingang `interleaver_decode_soft`. 0 = sicher „0“, 255 = sicher „1“, 127 = Erasure |
| `r3_fecin_soft.txt` | 0…255 | Eingang jedes `fec_decode_soft`: Datenslots (nach Deinterleaver), DLCTRL (112 Werte), Sync-Info (64 Werte) |
| `r4_dec_bytes.txt` | hex-Byte | Ausgang jedes `fec_decode_soft` (bei DLCTRL/Sync-Info noch gescrambelt) |
| `r5_result.txt` | Text | Sync-Zeitpunkt, je Slot `crc_ok`, `payload_match` |

### 8.5 Dateien eines `loop_*`-Satzes

| Datei | Zeileninhalt | Bedeutung |
|---|---|---|
| `events.txt` | Text | Zeitpunkte (laufender `sf`/`sym`): UE-Sync, RACH-Detektion in der BS (`rach_timing`), Nutzer angelegt, UE assoziiert, TX-Offset-Anpassungen |
| `b0_bs_rxin_i12.txt` | `I Q`, 68 je Symbol | UL-Signal am BS-Eingang (12 Bit), ein Datensatz je Symbol; Kopf mit BS-Zählern `bs_rx_subframe/bs_rx_symbol` und `alloc_user` |
| `b1_bs_rxfreq.txt` | `re im`, 64 je Symbol | `rxdata_f[rx_symbol]` der BS, nur für Symbole, in denen der `ofdmframesync`-Callback wirklich ein Symbol geliefert hat |
| `b2_bs_llr.txt` | 0…255 | Softbits der UL-Datenslots (Eingang Deinterleaver) |
| `b3_bs_fecin_soft.txt` | 0…255 | Eingang jedes `fec_decode_soft` der BS (RACH 64, ULCTRL 64, Datenslots) |
| `b4_bs_dec_bytes.txt` | hex-Byte | Ausgang jedes `fec_decode_soft` der BS |
| `u1_ue_fecin_bytes.txt` | hex-Byte | FEC-Eingang jedes vom UE gesendeten Kanals (RACH, ULCTRL, UL-Slots) – Sollwert zu `b4` |
| `d1_bs_fecin_bytes.txt` | hex-Byte | FEC-Eingang jedes von der BS gesendeten Kanals (DLCTRL gescrambelt, Sync-Info, DL-Slots) |
| `summary.txt` | `key wert` | MAC-Statistik beider Seiten (`chan_rx_succ/fail`, Bytes), Timing-Advance |

Die Kopfzeilen tragen hier nur `sf`/`sym` des Schleifendurchlaufs, in dem der Aufruf stattfand (kein `kind`/`slot`);
die Kanalart ergibt sich aus der Länge (3 Byte = RACH/ULCTRL/Sync-Info, 6 Byte = DLCTRL, sonst Datenslot).

### 8.6 `tables/`

| Datei | Inhalt |
|---|---|
| `const_qpsk.txt`, `const_qam16.txt`, `const_qam64.txt`, `const_qam256.txt` | Zeile i = Konstellationspunkt des Symbolindex i (`re im`) |
| `S0_freq.txt`, `S1_freq.txt` | Präambeln im Frequenzbereich (±1/0, unskaliert), 64 Bins |
| `s0_time.txt`, `s1_time.txt` | Präambeln im Zeitbereich (64 Samples, ohne CP) |
| `pilot_pn.txt` | 510 Bit der Pilot-PN (m-Sequenz m = 8) ab Reset |
| `pilot_bin_order.txt` | Reihenfolge, in der die PN-Bits auf die Pilot-Bins fallen: 46 51 56 61 2 7 12 17 |
| `data_bin_order.txt` | Belegungsreihenfolge der Bins durch `phy_mod` für Pilot- und Nicht-Pilot-Symbole |
| `intlv_perm_mcs0…6.txt` | Interleaver als **Bitpermutation**: Zeile i = Ausgangs-Bitindex des Eingangsbits i (MSB-first-Zählung) |
| `scramble_mask.txt` | XOR-Maske des Scramblers je Byteposition (`b4 6a 8b c5`, periodisch) |

### 8.7 MCS-Tabelle (aus `cfg.txt`, **gemessen**; Formeln `HNAP/src/phy/phy_common.c:120-125`, `LQ/src/fec/src/fec.c:225,230,324-342`)

| MCS | Modulation | bps | FEC | TBS [Byte] | codiert [Byte] | Interleaver M×N | Mod.-Symbole |
|---:|---|---:|---|---:|---:|---|---:|
| 0 | QPSK   | 2 | K=7, r=1/2 | 62  | 126 | 12×11 | 504 |
| 1 | QPSK   | 2 | K=7, r=3/4 | 93  | 125 | 12×11 | 500 |
| 2 | 16-QAM | 4 | K=7, r=1/2 | 125 | 252 | 16×16 | 504 |
| 3 | 16-QAM | 4 | K=7, r=3/4 | 187 | 251 | 16×16 | 502 |
| 4 | 64-QAM | 6 | K=7, r=1/2 | 188 | 378 | 20×19 | 504 |
| 5 | 64-QAM | 6 | K=7, r=3/4 | 282 | 377 | 20×19 | 503 |
| 6 | 256-QAM| 8 | K=7, r=1/2 | 251 | 504 | 23×22 | 504 |

Steuerkanäle (immer QPSK, r = 1/2, kein Interleaver): DLCTRL 6 Byte → 14 Byte → 56 Symbole;
Sync-Info/ULCTRL/RACH 3 Byte → 8 Byte → 32 Symbole.

---

## 9. Verifikation der Vektoren

### 9.1 Selbsttest im Harness: IDFT-Kontrolle

Für jedes Datensymbol wird aus dem abgegriffenen `X[k]` eine naive IDFT in `double` gerechnet,
`x[n] = Σ_k X[k]·exp(+j2πkn/64)` **ohne** 1/N, und mit `_y[4+n]` sowie dem CP `_y[0…3] = x[60…63]` verglichen.
Maximale Abweichung über alle Sätze: 4,7·10⁻⁷ (`summary.txt`, `idft_check_max_abs_err`) **(gemessen)**.
Damit sind IFFT-Konvention, Skalierung und CP-Lage belegt.

### 9.2 Unabhängiges Modell `check_vectors.py`

`python3 REF/harness/check_vectors.py <satz>` rechnet die komplette Sendekette **ohne liquid** in Python/numpy
nach und vergleicht jede Stufe mit dem Dump:

- A: Bit↔Byte, CRC16/CRC8, Scrambler, Faltungscode + Punktierung, Interleaver, Repack
- B: Ressourcen-Mapping (Symbol-/Bin-Positionen), bei DL zusätzlich „unbelegte Bins = 0“
- C: `g_data`, Pilot-PN inkl. Reset-Zeitpunkten, IFFT + CP, S0a/S0b/S1 aus eigener m-Sequenz, int16/12-Bit

Ergebnis **(gemessen)**:

```
dl_mix:  mode=dl   Prüfungen A=480 B=2036 C=3070  Fehler=0
dl_mcs0…6: je      Prüfungen A=60  B=250  C=383   Fehler=0
ul_mix:  mode=ul   Prüfungen A=380 B=1024 C=2904  Fehler=0
ul_rach: mode=rach Prüfungen A=5   B=61   C=131   Fehler=0
```

Gegenprobe: sieben gezielt verfälschte Werte in einer Kopie von `dl_mix` (je einer in `s1`, `s2`, `s3`, `s4`,
`s6`, `s7_f`, `s7_i16`) wurden alle erkannt (20+ Fehlermeldungen) **(gemessen)**. Das Skript ist damit zugleich
die kompakteste ausführbare Spezifikation der TX-Kette (ca. 200 Zeilen) und als Golden Model für
HDL-Testbenches verwendbar.

### 9.3 Loopback

Alle nach dem ersten Sync gesendeten Datenslots werden vom echten UE-Empfänger CRC-richtig und bytegleich
dekodiert **(gemessen)**: `dl_mix` 59 von 59 (alle sieben MCS inkl. 256-QAM und Broadcast), `dl_mcs0…6` je 4 von 4 –
trotz 12-Bit-Quantisierung des Signals. Der Sync wird jeweils beim Einspeisen von Subframe 0, Symbol 61 (S1)
gemeldet (`r5_result.txt`).

Geschlossene Schleife (`loop_*`, 48 Subframes) **(gemessen)**: UE-Sync beim Einspeisen von Subframe 0/Symbol 61
(`rx_offset = 68`), RACH-Präambel in der BS erkannt in Schleifen-Subframe 1/Symbol 22 mit `rach_timing = 0`,
Nutzer 2 angelegt, UE assoziiert in Subframe 2/Symbol 62. Der dekodierte Association Request `07 00 e6`
(`b4`) ist bytegleich zum gesendeten (`u1`). Danach MCS 0: UE 75 Kanäle ok / 0 fehlerhaft, BS 74 / 0;
MCS 6: UE 38 / 0, BS 38 / 0 (weitere Stichproben MCS 3 und 5 ebenfalls ohne Fehler).

### 9.4 Reproduzierbarkeit: Lauf-zu-Lauf und Build-Variante

- Lauf-zu-Lauf (gleiche Binärdatei): alle Dateien bitgleich **(gemessen)**.
- „portable“ gegen „native“ (FFTW + SSE), gleiche Eingangsdaten **(gemessen)**:

| Stufe | Unterschied |
|---|---|
| `s0…s6` (alle Bit-/Symbolstufen, IFFT-Eingang), `tables/` | **identisch** |
| `s7_time_f` | ca. 60 % der Werte verschieden, max. 5,2·10⁻⁷ |
| `s7_time_i16` (I16) | 62 von 278 528 Werten um ±1 LSB (`dl_mix`), 52 von 278 528 (`ul_mix`) |
| `r0_rxin_i12` (I12) | 3 von 139 264 Werten um ±1 LSB |
| `r1_rxfreq` (entzerrte Symbole) | max. 1,9·10⁻⁴ nach 2 Subframes (`dl_mcs6`), **max. 1,5·10⁻² nach 16 Subframes** (`dl_mix`) |
| `r2_llr`, `r3_fecin_soft` | 7603 von 136 896 Softbits verschieden, max. 22 LSB (`dl_mix`) |
| `r4_dec_bytes`, CRC-Ergebnisse | **identisch** |
| `loop_*`: `b4_bs_dec_bytes`, `u1`, `d1`, `events`, `summary` | **identisch** |
| `loop_*`: `b0_bs_rxin_i12`, `b1_bs_rxfreq` (MCS 6 auch `b2`, `b3`) | verschieden (gleiche Ursache) |

Folgerung: Die **Sendekette** ist bis zum IFFT-Eingang exakt, im Zeitbereich bis auf ±1 LSB der 16-Bit-Skalierung
definiert. Die **Empfangskette** enthält Regelschleifen (Pilot-Phasen-/CFO-Nachführung in `ofdmframesync`), die
winzige Rundungsunterschiede über die Zeit auf Prozent-Niveau verstärken. Ein HDL-Empfänger kann deshalb
**nicht** wertgenau gegen `r1…r3` geprüft werden, sondern nur über dekodierte Bytes/CRC und Toleranzmaße (EVM).

---

## 10. Aus den Vektoren belegte Detail-Befunde (HDL-relevant)

1. **DL-Datenslot liegt ein Symbol neben dem Pilotraster.** `phy_map_dlslot` belegt die Symbole
   `4+15·s … 17+15·s` (`HNAP/src/phy/phy_bs.c:212-213`), `gen_pilot_symbols` legt das 14-Symbol-Pilotmuster aber
   ab `3+15·s` an (`HNAP/src/phy/phy_common.c:219`). Folge **(gemessen in `s5_map_freq`)**: im Slot sind
   6 Pilot-Symbole (5, 7, …, 15 bei s = 0) und 8 Nicht-Pilot-Symbole → 6·32 + 8·40 = 512 Plätze für 504 Symbole;
   das letzte Slot-Symbol (17, 32, 47, 62) trägt nur 32 statt 40 Symbole (bei r = 3/4: 28/30/31). Symbol
   `3+15·s` (3, 18, 33, 48) ist ein reines Pilot-Symbol (8 Piloten, keine Daten), Symbol 2 ist leer.
   `get_tbs_size` rechnet dagegen mit 7 Pilot-Symbolen (`phy_common.c:122`). Der UE-Empfänger benutzt dieselben
   Indizes (`HNAP/src/phy/phy_ue.c:272-273`), das Verhalten ist also konsistent und muss in HDL genau so
   nachgebildet werden.
2. **UL-Datenslot liegt auf dem Raster:** Symbole `15·s (+4 für s ≥ 2)` … `+13` (`phy_ue.c:679-685`), Pilotmuster
   ab demselben Index (`phy_common.c:225-228`) → 7 Pilot- + 7 Nicht-Pilot-Symbole = exakt 504 Plätze. ULCTRL auf
   Symbol 30 und 32 (`phy_ue.c:628`, `phy_common.c:231-232`).
3. **Pilot-PN der BS läuft frei** und wird nur einmal pro Frame zurückgesetzt (vor S0a in Subframe 0, Symbol 59;
   `phy_bs.c:530-532`, `LQ/src/multichannel/src/ofdmframegen.c:214-216`). Jedes Pilot-Symbol verbraucht 8 PN-Bit
   in der Bin-Reihenfolge 46, 51, 56, 61, 2, 7, 12, 17 (`ofdmframegen.c:287-297`). Der allererste Frame nach
   Programmstart beginnt ebenfalls im Reset-Zustand, hat aber in Subframe 0 eine andere PN-Phase als spätere
   Frames – deshalb enthält `dl_mix` zwei Frames. **Der UE setzt die PN vor jedem Pilot-Symbol zurück**
   (`phy_ue.c:541`), sendet also immer dieselben 8 Pilotwerte.
4. **Die BS sendet Piloten auch in unbenutzten Slots:** jedes Symbol mit `pilot_symbols_tx == PILOT` geht durch
   `ofdmframegen_writesymbol` (`phy_bs.c:539-540`); in `dl_*` haben solche Symbole 8 belegte Bins bei 0 Datenbins
   **(gemessen)**, z. B. Subframe 0, Symbole 48…58.
5. **Sync-Block in Subframe 0:** Symbol 59 S0a, 60 S0b, 61 S1, 62 Sync-Info (mit Piloten), 63 leer
   (`phy_bs.c:530-538`). Sync-Info = `{rxgain, txgain, CRC8}`, gescrambelt, r = 1/2, 32 QPSK-Symbole auf den
   Daten-Bins in aufsteigender Bin-Reihenfolge (`phy_bs.c:123-164`); im Harness `rxgain = txgain = −128 = 0x80`
   (`phy_bs.c:83-84`) → Klartext `80 80 6c`, nach Scrambler `34 ea e7` **(gemessen)**.
6. **DLCTRL-Nibble-Reihenfolge:** `dlctrl_alloc_t` ist ein Bitfeld `h4:4, l4:4` (`HNAP/src/phy/phy_common.h:45-46`);
   mit gcc (little-endian) liegt `h4` im **unteren** Nibble. Beleg: Zuweisung DL = (2, 2, 2, 0), UL = (10, 8, 6, 13),
   ULCTRL = (9, 12) ergibt die Bytes `22 02 8a d6 c9` + CRC8 `57` **(gemessen, `s0_prescramble_bytes.txt`)**,
   d. h. Byte = `slot[i+1] << 4 | slot[i]`. Danach CRC8 über 5 Byte, Scrambler über 6 Byte
   (`phy_bs.c:237-243`), 56 QPSK-Symbole auf Symbol 0 (32) und Symbol 1 (24).
7. **CRC:** liquid-CRC, bitreflektiert, Init und Schluss-XOR `~0` (`LQ/src/fec/src/crc.c:251-293`), Polynome 0x07
   bzw. 0x8005 (`LQ/include/liquid.internal.h:83-84`). CRC16 steht Big-Endian in den letzten zwei Kanalbytes
   (`HNAP/src/mac/mac_channels.c:116-119`). Datenslots werden **nicht** gescrambelt.
8. **Faltungscode:** K = 7, Polynome 0x6d/0x4f (`FEC/fec.h:13-14`), Schieberegister `sr = (sr<<1)|bit`, Ausgabe
   `parity(sr & poly[r])`, MSB-first, 6 Tail-Nullen, Null-Auffüllung auf Bytegrenze (`LQ/src/fec/src/fec_conv.c:79-132`).
   Rate 3/4: Punktiermatrix `[1 1 0; 1 0 1]`, Spaltenindex läuft über Tail weiter
   (`LQ/src/fec/src/fec_conv_pmatrix.c:32-35`, `fec_conv_punctured.c:88-158`).
9. **Interleaver:** 4 Durchgänge (Byte-Tausch, dann maskierte Tausche 0x0f, 0x55, 0x33) – insgesamt eine feste
   **Bitpermutation** je MCS (`LQ/src/fec/src/interleaver.c:123-134,192-284`); als Tabelle in
   `tables/intlv_perm_mcs*.txt`. Bei ungerader Bytezahl (MCS 1, 3, 5) bleibt das letzte Byte an seinem Platz.
10. **Repack füllt mit Nullbits auf** (`LQ/src/utility/src/pack_bytes.c:331-338`): MCS 5 hat 3016 codierte Bit →
    503 Symbole, das letzte mit 4 Datenbit + 2 Nullbit. `get_tbs_size` schneidet bei MCS 3 ab (1500 Bit → 187 Byte).
11. **Zeitbereich:** `g_data = 1/√40 = 0,158113882` (`ofdmframegen.c:165`), IFFT unnormiert, CP = letzte 4 Samples,
    kein Taper (`taper_len = 0`, `phy_bs.c:52`). Mittlere Leistung eines voll belegten Symbols = 1; gemessen über
    `dl_mix` 0,88 (leere Symbole eingerechnet), größter Komponentenbetrag 3,06 → I16-Spitze ≈ 25 100 von 32 767,
    keine Übersteuerung. Der Skalierungsfaktor ist **8196**, nicht 8192 (`pluto.c:219-220`); die Warnschwelle
    liegt bei |x| ≥ 4 (`pluto.c:223-226`), dort wäre der int16-Cast bereits übergelaufen (8196·4 = 32 784).
12. **UE schreibt den TX-Puffer nicht immer:** im RA-Ablauf wird bei `tx_symb == 49` und `== 54` nur PTT gesetzt,
    `txbuf_time` bleibt unberührt (`phy_ue.c:519-521,532-533`); in `ul_rach` als `type=unwritten` markiert.
    Was dann gesendet wird, hängt vom Aufrufer ab (alter Pufferinhalt; `client.c:188-189` benutzt einen
    Zwei-Symbol-Puffer).
13. **UE löscht `txdata_f` nicht** (die BS schon, `phy_bs.c:547`). Wird ein Slot mit weniger Symbolen neu belegt
    als zwei Subframes zuvor, bleiben alte Symbole stehen und werden mitgesendet. Beleg **(gemessen, `ul_mix`)**:
    Subframe 2, Slot 0 (MCS 1, 500 Symbole) – in Symbol 13 tragen die Bins 60…63 noch die QPSK-Werte aus
    Subframe 0 (MCS 0). Der Empfänger ignoriert diese Positionen.
14. **PTT-Markierung kann vor einem genutzten Symbol fallen:** Bei UL-Slot 1 und ULCTRL-Slot 0 im selben Subframe
    steht Symbol 29 auf `PTT_DOWN`, Symbol 30 auf `DATA` (`ul_symbol_alloc.txt`, sf 1) – Slot 1 wird vor dem ULCTRL
    abgebildet (`mac_ue.c:212-277`) und sieht Symbol 30 noch als unbenutzt (`phy_ue.c:711-712`), der ULCTRL setzt
    kein `PTT_UP` mehr, weil Symbol 28 belegt ist (`phy_ue.c:635-636`). Nur relevant, wenn die PL das PTT-Signal
    aus dieser Tabelle ableitet.
15. **RX-Softbits:** die letzten `bps` LLRs jedes Datenslots sind uninitialisiert (Abschnitt 7.3). Bei r = 1/2
    verteilt der Deinterleaver sie auf echte Codebits (MCS 0: Positionen 86 und 559 des Viterbi-Eingangs),
    bei r = 3/4 bleiben sie am Ende. Das ist die Ursache des Fehlerbodens von MCS 5 in `test_mac`
    (Abschnitt 5.5 Nr. 3). Gilt für UE- und BS-Empfänger (`phy_ue.c:275-276`, `phy_bs.c:338-339`).

---

## 11. Grenzen und offene Punkte (OFFEN)

- **Die Sätze `ul_mix`/`ul_rach` sind nicht durch einen Empfänger gegengeprüft**, nur durch das Python-Modell
  (der BS-Empfänger läuft nur im Modus `loop`, dort mit MAC-erzeugten statt Zufallsdaten und nur einer MCS je Lauf).
- **Im Modus `loop` fehlen die TX-Zwischenstufen** (`s2…s7`) und die Zuordnung Kanal ↔ Slot in den Kopfzeilen;
  Timing-Advance ist im idealen Kanal immer 0, die TA-Messung der BS (`rach_timing ≠ 0`) wird also nicht geübt.
- **Nutzdaten sind Zufallsbytes mit gültigem CRC16**, keine gültige Folge von MAC-Nachrichten. MAC-Framing
  (Fragmentierung, Steuernachrichten) ist nicht Teil der Vektoren.
- **Kein Kanal, kein CFO, kein Timing-Versatz in Loopback und `loop`** (ideale Kopplung, nur 12-Bit-Quantisierung).
  RX-Vektoren unter Kanaleinfluss fehlen; das Verhalten mit Kanal zeigt nur `test_mac`/`test_cfo_estimation`
  (dort ohne Dumps).
- **Nur die Default-Konfiguration** (`phy_config_default_64`); andere `subcarrier_alloc`/`pilot_symbols` aus
  `config.txt` sind nicht vermessen.
- **Interne Zwischenwerte von `ofdmframesync`** (Detektor-Metriken, Kanalschätzung `G`, Phasennachführung)
  werden nicht gedumpt – nur dessen Ausgang `r1_rxfreq`.
- **ARM-Zielbuild**: ob dort FFTW gelinkt wird und wie groß die Abweichung zu x86 ist, wurde nicht geprüft.
- **12-Bit-Pfad**: `I12 = I16 >> 4` gilt für den Standard-`axi_ad9361`-Kern ohne IQ-Korrektur; Interpolation ×8
  (`pluto.c:193`, `sampling_frequency = fs·8`) und FIR sind nicht modelliert.
- **Struct-Spiegel** im Harness hängt an der internen liquid-Struktur (Abschnitt 7.1).
- `test_mac` misst wegen `BS_SEND_ENABLE 0` keine DL-BER; ein Lauf mit umgeschalteten Makros wäre eine
  Quelländerung und wurde nicht gemacht.

---

## 12. Reproduktion in Kurzform

```bash
cd /home/kevin/claude-ralph/hnap/fpga/ref
./build_ref.sh                       # Bibliotheken, test_mac, test_cfo_estimation, hnap_vecdump
./gen_vectors.sh                     # vectors/ neu erzeugen + check_vectors.py über alle Sätze
(cd run && ./run_test_mac.sh)        # test_mac MCS 0..6 (lange Laufzeit)
(cd run/test_cfo && rm -f *.bin && ../../build/hnap/test_cfo_estimation)
(cd vectors && sha256sum -c --quiet SHA256SUMS)   # Vergleich mit den abgelegten Prüfsummen
```

Die abgelegten Vektoren stammen aus der Variante „portable“. Auf einem anderen Host/Compiler können sich
`s7_time_f`/`s7_time_i16` und alle `r*`-Dateien im Rahmen von Abschnitt 9.4 unterscheiden; `s0…s6` und `tables/`
sowie die Byte-Dateien der `loop_*`-Sätze müssen identisch sein.
