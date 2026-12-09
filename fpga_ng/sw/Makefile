# sw/Makefile - Ueberlagerungs-Build der PS-Software (AP-50): unveraenderte HNAP-MAC + Andockschicht an die PL
#
#   make                      natives Programm build/<arch>/hnap_pl und Werkzeuge (Testzwecke, x86)
#   make arm-static           Zielsystem (LibreSDR, Cortex-A9), statisch, ab Zeile 93; CROSS=<praefix> nur dynamisch (R8)
#   make PATCHED=1            Rueckfall: MAC mit sw/patch/mac_bs_ctxidx.patch, ohne pl_fs_shim.c
#   make gen                  sw/gen/symtab_v1.h aus rtl/rom/symtab_v1.hex neu erzeugen; HNAP-NG: dazu
#                             sw/gen/symtab_ng1.{hex,h} (tools/gen_symtab_ng.py) und sw/hnap_regs.h aus
#                             ng/rtl/ng_regs.yaml
#
# Der HNAP-Baum (HNAP4PlutoSDR) wird nur gelesen; der Patch wird auf eine Kopie im Build-Verzeichnis angewandt.
#
# HNAP-NG Stufe A (ng/fpga/einbau_plan.md §1.6, §5 Nr. 6): mac_ue.c geht als Kopie $(MAC_UE_NG) ein, in der
# NUM_MCS_SCHEMES (7, H/phy/phy_common.h:33; benutzt in H/mac/mac_ue.c:96,112) durch HNAP_TBS_COUNT (15, aus
# hnap_regs.h = ng_regs.yaml) ersetzt ist - nach dem Muster von mac_bs_patched.c unten. Eine Kopie von phy_common.h
# per -I reicht nicht: phy_ue.h holt "phy_common.h" aus dem eigenen Verzeichnis (H/phy/phy_ue.h:22).
# Die Rezeptzeile prüft, dass genau die zwei erwarteten Stellen ersetzt sind (sonst hat sich mac_ue.c geändert).
#
# HNAP-NG Stufe C, Meilenstein C1 (ng/fpga/einbau_plan_c.md §4, Arbeitspaket C1.10): zweites Programm hnap_ng, eigene Ziele,
# die Regeln von hnap_pl und die Ziele all/arm-static bleiben, wie sie waren:
#   make ng                   build/<arch>/hnap_ng (nativ): hnap_ng_main.c, phy_ng_bs.c, phy_ng_ue.c, pl_common.c, pl_tbs.c,
#                             pl_radio.c, pl_io_uio.c und aus ng/mac/src nur ngm_dci.c (Musterbetrieb ohne MAC)
#   make ng NG_MAC=1          dazu der MAC-Kern ng/mac/src/ngm_*.c (samt ngm_tap.c mit H/mac/tap_dev.c und H/util/log.c),
#                             übersetzt mit -DHNAP_NG_MAC=1 – der einzige Schalter für den Anschluss der MAC (ngm_phy.h)
#   make arm-static-ng [NG_MAC=1] [ARM_OUT=<verz>]   dasselbe für das Zielsystem wie arm-static (Vitis-gcc, statisch,
#                             liquid nur crc.c/byte_utilities.c) -> $(ARM_OUT)/hnap_ng
#   make arm-static-c1 [ARM_OUT=<verz>]   (C1.11) alles für das Gerät in einem Schritt: hnap_pl, hnapctl, iqcap, iqplay,
#                             hnap_ng (Musterbetrieb) und hnap_ng_mac (mit MAC) nebeneinander in $(ARM_OUT)
# Keine alte MAC im Programm (Plan §4 "entfällt"); pl_common.c braucht von liquid nur die CRC (pl_ng_muster).
#
# Meilenstein C2 (ng/fpga/einbau_plan_c.md §5.2, Arbeitspaket C2.12): dieselben Programme und Ziele; hnap_ng erkennt den
# Bitstrom beim Start (FEATURES[8], VERSION >= 4.0) und läuft an einem Bitstrom C1 wie bisher. Neu sind nur die Tafel
# gen/symtab_ng3.h (C2.5, fpga_ng/tools/gen_symtab_ng3.py) als Voraussetzung der Töne und zwei Ziele mit Vorprüfung:
#   make arm-static-c2 [ARM_OUT=<verz>]   wie arm-static-c1, prüft vorher, dass gen/symtab_ng2.h, gen/symtab_ng3.h und die
#                             C2-Register in hnap_regs.h da sind (ohne die Tafeln übersetzt hnap_ng zwar, bricht aber beim
#                             Start mit sw_en bzw. ton_en ab)
#   make ng-c2                natives hnap_ng mit MAC (= make ng NG_MAC=1) mit derselben Vorprüfung
#
# Meilenstein C3 (ng/fpga/einbau_plan_c.md §5.3, Arbeitspaket C3.14): dieselben Quellen; hnap_ng des Stands C3 läuft nur an einem
# Bitstrom mit VERSION >= 5.0 und FEATURES[10] (sonst Abbruch ohne Schreibzugriff) und braucht die Tafeln gen/symtab_ng3.h (Stufe
# 1, --ra-alt) und gen/symtab_ng4.h (C3.4, fpga_ng/tools/gen_symtab_ng4.py; ohne sie übersetzt hnap_ng, bricht aber ohne
# --ra-alt beim Start ab). Neue Ziele mit Vorprüfung:
#   make arm-static-c3 [ARM_OUT_C3=<verz>]   für das Gerät: hnapctl, iqcap, iqplay, hnap_ng (Musterbetrieb) und hnap_ng_mac
#                             (MAC) in $(ARM_OUT_C3) (Vorgabe build/arm_static_c3 - neben build/arm_static, damit die Programme
#                             des Stands C2 dort liegen bleiben). Ohne hnap_pl: es läuft an einem Bitstrom der Stufe 3 nicht
#                             (FEATURES[5] = 0) und entfällt mit C3.20. Prüft vorher gen/symtab_ng3.h, gen/symtab_ng4.h und die
#                             C3-Register (HNAP_REG_NG_SYNC) in hnap_regs.h. Ruft make rekursiv mit ARM_OUT = $(ARM_OUT_C3) auf.
#   make arm-static-c3-stufe1 [ARM_OUT_C3=<verz>]   dasselbe ohne die Prüfung auf gen/symtab_ng4.h (nur für --ra-alt, Stufe 1)
#   make ng-c3                natives hnap_ng mit MAC (= make ng NG_MAC=1) mit der Vorprüfung von arm-static-c3
#
# C3.20 (Stufe 3 des Abbaus, ng/fpga/c3_naht.md §12, §14): die alte MAC ist aus dem Bau genommen. hnap_pl (hnap_pl_main.c,
# phy_pl_bs.c, phy_pl_ue.c, pl_event_loop.c, pl_fs_shim.c mit H/mac/mac_*.c, mac_ue_ng.c, mac_bs_patched.c, H/util/ringbuf.c)
# wird nicht mehr gebaut - es liefe an einem Bitstrom der Stufe 3 ohnehin nicht. Aus dem HNAP-Baum bleiben nur
# H/mac/tap_dev.c und H/util/log.c (für ngm_tap.c, NG_MAC=1) und die Kopfdateien. PATCHED entfällt. Die Ziele heißen weiter so:
#   make                      build/<arch>/hnap_ng (NG_MAC wie gesetzt) und die Werkzeuge hnapctl, iqcap, iqplay
#   make arm-static           nur noch die Werkzeuge für das Zielsystem; arm-static-c1/-c2 dazu hnap_ng und hnap_ng_mac
#   make arm-static-c3        wie bisher; arm-static-c3-stufe1 (--ra-alt) entfällt mit der Option

HERE          := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
FPGA          := $(abspath $(HERE)/..)
HNAP          ?= $(abspath $(FPGA)/../HNAP4PlutoSDR)
LIQUID_PREFIX ?= $(FPGA)/ref/prefix
CROSS         ?=
CC            := $(CROSS)gcc
ARCH          := $(if $(CROSS),arm,native)
STATIC_LIQUID ?= 0
OUT           := $(HERE)/build/$(ARCH)$(if $(filter 1,$(STATIC_LIQUID)),_static,)
S             := $(HNAP)/src
NG            ?= $(abspath $(FPGA)/../ng)
# C3.20: MAC_UE_NG, MAC_SRC, MAC_BS, SHIM, PL_SRC (alte MAC, hnap_pl) entfallen

CFLAGS  := -std=gnu11 -O2 -g -fcommon -Wall -Wno-unused-variable -Wno-unused-but-set-variable \
           -DMAC_ENABLE_TAP_DEV -I$(HERE) -I$(HNAP) -I$(S) -I$(S)/mac -I$(S)/phy -I$(S)/platform -I$(S)/util \
           -I$(LIQUID_PREFIX)/include
ifeq ($(STATIC_LIQUID),1)
LIBS    := $(LIQUID_PREFIX)/lib/libliquid.a -lm -lpthread -ldl
else
LIBS    := -L$(LIQUID_PREFIX)/lib -Wl,-rpath,$(LIQUID_PREFIX)/lib -lliquid -lm -lpthread -ldl
endif
TOOLS   := $(OUT)/hnapctl $(OUT)/iqcap $(OUT)/iqplay

.PHONY: all gen clean arm-static
all: $(OUT)/hnap_ng $(TOOLS)                       # C3.20: war $(OUT)/hnap_pl $(TOOLS)

gen:
	python3 $(HERE)/tools/gen_symtab_h.py $(FPGA)/rtl/rom/symtab_v1.hex $(HERE)/gen/symtab_v1.h
	python3 -B $(FPGA)/tools/gen_symtab_ng.py -o $(HERE)/gen
	python3 $(HERE)/tools/gen_symtab_h.py $(HERE)/gen/symtab_ng1.hex $(HERE)/gen/symtab_ng1.h \
	    'tools/gen_symtab_ng.py (symtab_ng1.hex)'
	python3 $(HERE)/tools/gen_regs_h.py $(NG)/rtl/ng_regs.yaml $(HERE)/hnap_regs.h

# C3.20: die Regeln für mac_ue_ng.c, mac_bs_patched.c und hnap_pl entfallen (alte MAC aus dem Bau)

TOOL_DEP := $(HERE)/tools/hnap_tools.c $(HERE)/tools/hnap_tools.h $(HERE)/pl_io_uio.c $(HERE)/pl_io.h $(HERE)/hnap_regs.h
$(OUT)/%: $(HERE)/tools/%.c $(TOOL_DEP)
	mkdir -p $(OUT)
	$(CC) -std=gnu11 -O2 -Wall -I$(HERE) -I$(HERE)/tools -o $@ $< $(HERE)/tools/hnap_tools.c $(HERE)/pl_io_uio.c

clean:
	rm -rf $(HERE)/build

# ------------------------------------------------------------------------------------------------------------------
# make arm-static [ARM_OUT=<verz>]   Zielsystem (LibreSDR, Cortex-A9), statisch wie die am Geraet laufenden
#   TETRA-Programme (AP-53, docs/11 R8): -march=armv7-a -pthread -static (TV2/sw/Makefile:249;
#   TV2/docs/spec/15_BUILD_DEPLOY.md:773-774), ohne Abhaengigkeit von der glibc des Raspbian-Abbilds.
#   Ergebnis: $(ARM_OUT)/hnap_pl, hnapctl, iqcap, iqplay (Objekte der liquid-CRC unter $(ARM_OUT)/obj).
#   Compiler fest der Vitis-gcc (TV2/toolchain.conf:85-87); ARM_CHECK prueft Triplett und Version als erste
#   Befehlszeile jedes Rezepts, das $(ARM_CC) aufruft, also vor jedem Uebersetzen.
#   Unabhaengig von CROSS, PATCHED, STATIC_LIQUID und OUT: hnap_pl ist immer die ungepatchte Variante mit
#   pl_fs_shim.c, liquid geht nur mit crc.c und byte_utilities.c ein (wie tb/ap50/run_ap50.py:97-103).
#   HNAP-NG: mac_ue.c als Kopie $(MAC_UE_NG) (in $(MAC_SRC), unabhängig von ARM_OUT unter build/gen).
#   Warnschalter wie sw/Makefile:34 (-Wall, ohne -Wextra), kein -Werror (HNAP-MAC mituebersetzt, TV2 15:779-782), kein Strippen
#   (Symbole fuer die Erstinbetriebnahme; TETRA strippt, 15:783-786). Abweichungen: docs/abweichungen/ap53.md.
ARM_CC      ?= /opt/Xilinx/Vitis/2022.2/gnu/aarch32/lin/gcc-arm-linux-gnueabi/bin/arm-linux-gnueabihf-gcc
ARM_TRIPLET := arm-xilinx-linux-gnueabi
ARM_VERSION := 11.2.0
ARM_OUT     ?= $(HERE)/build/arm_static
ARM_L       := $(FPGA)/ref/src/liquid-dsp
ARM_CFLAGS  := -std=gnu11 -O2 -g -fcommon -Wall -Wno-unused-variable -Wno-unused-but-set-variable \
               -DMAC_ENABLE_TAP_DEV -I$(HERE) -I$(HNAP) -I$(S) -I$(S)/mac -I$(S)/phy -I$(S)/platform -I$(S)/util \
               -I$(LIQUID_PREFIX)/include -march=armv7-a -pthread
ARM_LCFLAGS := -std=gnu11 -O2 -march=armv7-a -I$(ARM_L) -I$(ARM_L)/include
ARM_LDFLAGS := -static -pthread
ARM_LIBS    := -lm -lpthread -ldl
ARM_CHECK   := test "$$($(ARM_CC) -dumpmachine)" = $(ARM_TRIPLET) && test "$$($(ARM_CC) -dumpversion)" = $(ARM_VERSION) \
               || { echo "arm-static: $(ARM_CC) ist nicht $(ARM_TRIPLET) $(ARM_VERSION) (TV2/toolchain.conf:85-87), Abbruch" >&2; exit 1; }
ARM_LIQ     := $(ARM_OUT)/obj/liquid_crc.o $(ARM_OUT)/obj/liquid_byte_utilities.o
ARM_HDR     := $(wildcard $(HERE)/*.h) $(HERE)/gen/symtab_ng1.h $(HERE)/tools/hnap_tools.h
ARM_TOOLS   := $(ARM_OUT)/hnapctl $(ARM_OUT)/iqcap $(ARM_OUT)/iqplay

arm-static: $(ARM_TOOLS)                           # C3.20: ohne $(ARM_OUT)/hnap_pl

$(ARM_OUT)/obj/liquid_crc.o: $(ARM_L)/src/fec/src/crc.c
	$(ARM_CHECK)
	mkdir -p $(@D)
	$(ARM_CC) $(ARM_LCFLAGS) -c $< -o $@

$(ARM_OUT)/obj/liquid_byte_utilities.o: $(ARM_L)/src/utility/src/byte_utilities.c
	$(ARM_CHECK)
	mkdir -p $(@D)
	$(ARM_CC) $(ARM_LCFLAGS) -c $< -o $@

# C3.20: die Regel für $(ARM_OUT)/hnap_pl entfällt

$(ARM_TOOLS): $(ARM_OUT)/%: $(HERE)/tools/%.c $(HERE)/tools/hnap_tools.c $(HERE)/pl_io_uio.c $(ARM_HDR)
	$(ARM_CHECK)
	mkdir -p $(@D)
	$(ARM_CC) $(ARM_CFLAGS) -I$(HERE)/tools $(ARM_LDFLAGS) -o $@ $< $(HERE)/tools/hnap_tools.c $(HERE)/pl_io_uio.c \
	    $(ARM_LIBS)

# ------------------------------------------------------------------------------------------------------------------
# hnap_ng (HNAP-NG Stufe C, C1; Kopf dieser Datei). NG_MAC=0: nur ngm_dci.c aus ng/mac/src (Steuerwort, Ring);
# NG_MAC=1: alle ngm_*.c, dazu H/mac/tap_dev.c und H/util/log.c für ngm_tap.c.
NG_MAC      ?= 0
NGM         := $(NG)/mac/src
NG_PL_SRC   := $(HERE)/phy_ng_bs.c $(HERE)/phy_ng_ue.c $(HERE)/pl_common.c $(HERE)/pl_tbs.c $(HERE)/pl_radio.c \
               $(HERE)/pl_io_uio.c
ifeq ($(NG_MAC),1)
NGM_SRC     := $(wildcard $(NGM)/ngm_*.c) $(S)/mac/tap_dev.c $(S)/util/log.c
else
NGM_SRC     := $(NGM)/ngm_dci.c
endif
NG_DEP      := $(HERE)/hnap_ng_main.c $(NG_PL_SRC) $(NGM_SRC) $(HERE)/*.h $(wildcard $(NGM)/*.h) $(HERE)/gen/symtab_ng1.h \
               $(wildcard $(HERE)/gen/symtab_ng2.h) $(wildcard $(HERE)/gen/symtab_ng3.h) $(wildcard $(HERE)/gen/symtab_ng4.h)
NG_DEFS     := -I$(NGM) -DHNAP_NG_MAC=$(NG_MAC)
# C1.15: der Schalter NG_MAC steht in einer Stempeldatei neben dem Programm; ändert er sich, wird hnap_ng neu gebaut
# (sonst hielte make ein mit NG_MAC=0 gebautes hnap_ng nach "make ng NG_MAC=1" für aktuell)
NG_STEMPEL  = echo 'NG_MAC=$(NG_MAC)' | cmp -s - $@ || echo 'NG_MAC=$(NG_MAC)' > $@

.PHONY: ng arm-static-ng ng_stempel_pruefen
ng: $(OUT)/hnap_ng

ng_stempel_pruefen:

$(OUT)/hnap_ng.ngmac: ng_stempel_pruefen
	mkdir -p $(@D)
	$(NG_STEMPEL)

$(OUT)/hnap_ng: $(NG_DEP) $(OUT)/hnap_ng.ngmac
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(NG_DEFS) -o $@ $(HERE)/hnap_ng_main.c $(NG_PL_SRC) $(NGM_SRC) $(LIBS)

arm-static-ng: $(ARM_OUT)/hnap_ng

$(ARM_OUT)/hnap_ng.ngmac: ng_stempel_pruefen
	mkdir -p $(@D)
	$(NG_STEMPEL)

$(ARM_OUT)/hnap_ng: $(NG_DEP) $(ARM_LIQ) $(ARM_HDR) $(ARM_OUT)/hnap_ng.ngmac
	$(ARM_CHECK)
	mkdir -p $(@D)
	$(ARM_CC) $(ARM_CFLAGS) $(NG_DEFS) $(ARM_LDFLAGS) -o $@ $(HERE)/hnap_ng_main.c $(NG_PL_SRC) $(NGM_SRC) $(ARM_LIQ) \
	    $(ARM_LIBS)

# ------------------------------------------------------------------------------------------------------------------
# make arm-static-c1 [ARM_OUT=<verz>]   (Arbeitspaket C1.11) alles für die Luftproben von C1 nebeneinander in $(ARM_OUT):
#   hnap_pl, hnapctl, iqcap, iqplay (wie arm-static), hnap_ng (Musterbetrieb, ohne MAC) und hnap_ng_mac (dasselbe Programm
#   mit dem MAC-Kern, -DHNAP_NG_MAC=1). hnap_ng_mac hat eine eigene Regel mit festen Quellen und festem Schalter, damit beide
#   Programme im selben Verzeichnis liegen können (die Regel von hnap_ng hängt am Schalter NG_MAC und seiner Stempeldatei).
#   Nur mit NG_MAC=0 (Vorgabe) aufrufen - sonst wäre auch hnap_ng die MAC-Fassung.
NGM_ALLE    := $(wildcard $(NGM)/ngm_*.c) $(S)/mac/tap_dev.c $(S)/util/log.c
.PHONY: arm-static-c1 arm_c1_pruefen
arm_c1_pruefen:
	@test "$(NG_MAC)" = 0 || { echo "arm-static-c1: ohne NG_MAC=1 aufrufen (hnap_ng = Musterbetrieb, hnap_ng_mac = MAC)" >&2; exit 1; }

$(ARM_OUT)/hnap_ng_mac: $(HERE)/hnap_ng_main.c $(NG_PL_SRC) $(NGM_ALLE) $(HERE)/*.h $(wildcard $(NGM)/*.h) \
                        $(HERE)/gen/symtab_ng1.h $(wildcard $(HERE)/gen/symtab_ng2.h) $(wildcard $(HERE)/gen/symtab_ng3.h) \
                        $(wildcard $(HERE)/gen/symtab_ng4.h) $(ARM_LIQ) $(ARM_HDR)
	$(ARM_CHECK)
	mkdir -p $(@D)
	$(ARM_CC) $(ARM_CFLAGS) -I$(NGM) -DHNAP_NG_MAC=1 $(ARM_LDFLAGS) -o $@ $(HERE)/hnap_ng_main.c $(NG_PL_SRC) $(NGM_ALLE) \
	    $(ARM_LIQ) $(ARM_LIBS)

arm-static-c1: arm_c1_pruefen arm-static $(ARM_OUT)/hnap_ng $(ARM_OUT)/hnap_ng_mac

# ------------------------------------------------------------------------------------------------------------------
# Meilenstein C2 (Arbeitspaket C2.12; Kopf dieser Datei): die Programme für die Luftprobe 3 sind dieselben wie bei
# arm-static-c1 (hnap_ng: Musterbetrieb, jetzt auch mit --ton; hnap_ng_mac: neue MAC mit Wiederholung und Tönen) - hier nur
# mit der Vorprüfung der Tafeln und der Registerdatei davor.
.PHONY: arm-static-c2 ng-c2 c2_pruefen
c2_pruefen:
	@test -f $(HERE)/gen/symtab_ng2.h || { echo "C2: $(HERE)/gen/symtab_ng2.h fehlt (fpga_ng/tools/gen_symtab_ng2.py)" >&2; exit 1; }
	@test -f $(HERE)/gen/symtab_ng3.h || { echo "C2: $(HERE)/gen/symtab_ng3.h fehlt (fpga_ng/tools/gen_symtab_ng3.py, C2.5)" >&2; exit 1; }
	@grep -q 'HNAP_REG_UE_TON' $(HERE)/hnap_regs.h || { echo "C2: hnap_regs.h ohne UE_TON (neu erzeugen aus ng/rtl/ng_regs.yaml, Ziel gen)" >&2; exit 1; }

arm-static-c2: c2_pruefen arm-static-c1

ng-c2: c2_pruefen
	$(MAKE) -C $(HERE) ng NG_MAC=1

# ------------------------------------------------------------------------------------------------------------------
# Meilenstein C3 (Arbeitspaket C3.14; Kopf dieser Datei): Programme für die Luftprobe 4 bzw. die Systemprobe ng/tb/c3. Eigenes
# Ausgabeverzeichnis (ARM_OUT_C3), die Regeln von arm-static/arm-static-c1 werden mit ARM_OUT = $(ARM_OUT_C3) wiederverwendet.
ARM_OUT_C3  ?= $(HERE)/build/arm_static_c3
.PHONY: arm-static-c3 ng-c3 c3_pruefen c3_pruefen_stufe1 arm_c3_teile
c3_pruefen_stufe1:                                 # C3.20: nur noch Teil von c3_pruefen (arm-static-c3-stufe1 entfällt)
	@test "$(NG_MAC)" = 0 || { echo "C3: ohne NG_MAC=1 aufrufen (hnap_ng = Musterbetrieb, hnap_ng_mac = MAC)" >&2; exit 1; }
	@test -f $(HERE)/gen/symtab_ng3.h || { echo "C3: $(HERE)/gen/symtab_ng3.h fehlt (fpga_ng/tools/gen_symtab_ng3.py, C2.5)" >&2; exit 1; }
	@grep -q 'HNAP_REG_NG_SYNC' $(HERE)/hnap_regs.h || { echo "C3: hnap_regs.h ohne NG_SYNC (neu erzeugen aus ng/rtl/ng_regs.yaml, C3.5)" >&2; exit 1; }

c3_pruefen: c3_pruefen_stufe1
	@test -f $(HERE)/gen/symtab_ng4.h || { echo "C3: $(HERE)/gen/symtab_ng4.h fehlt (fpga_ng/tools/gen_symtab_ng4.py, C3.4)" >&2; exit 1; }
	@grep -q 'HNAP_REG_UE_RA ' $(HERE)/hnap_regs.h || { echo "C3.20: hnap_regs.h ohne UE_RA (neu erzeugen aus ng/rtl/ng_regs.yaml, Ziel gen)" >&2; exit 1; }

arm_c3_teile: $(ARM_OUT)/hnapctl $(ARM_OUT)/iqcap $(ARM_OUT)/iqplay $(ARM_OUT)/hnap_ng $(ARM_OUT)/hnap_ng_mac

arm-static-c3: c3_pruefen
	$(MAKE) -C $(HERE) ARM_OUT=$(ARM_OUT_C3) NG_MAC=0 arm_c3_teile

ng-c3: c3_pruefen
	$(MAKE) -C $(HERE) ng NG_MAC=1

# Meilenstein C4 (Arbeitspaket C4.13; c4_naht.md §9): dieselben Quellen und Teile wie arm-static-c3, eigenes Verzeichnis
# (ARM_OUT_C4, Vorgabe build/arm_static_c4). Die Programme laufen auch an einem Bitstrom des Stands C3 (dann wie C3; Stand C4 nur
# mit VERSION >= 6.0 und FEATURES[9]). Prüft vorher die C4-Register (HNAP_REG_NG_STELL_AB) in hnap_regs.h.
ARM_OUT_C4  ?= $(HERE)/build/arm_static_c4
.PHONY: arm-static-c4 c4_pruefen
c4_pruefen: c3_pruefen
	@grep -q 'HNAP_REG_NG_STELL_AB ' $(HERE)/hnap_regs.h || { echo "C4: hnap_regs.h ohne NG_STELL_AB (neu erzeugen aus ng/rtl/ng_regs.yaml, Ziel gen)" >&2; exit 1; }
	@grep -q 'HNAP_REG_RX_SOND ' $(HERE)/hnap_regs.h || { echo "C4b: hnap_regs.h ohne RX_SOND (neu erzeugen aus ng/rtl/ng_regs.yaml, Ziel gen)" >&2; exit 1; }
	@test -f $(HERE)/gen/symtab_ng5.h || { echo "C4b: $(HERE)/gen/symtab_ng5.h fehlt (Tafel der Sondierung, --sond)" >&2; exit 1; }

arm-static-c4: c4_pruefen
	$(MAKE) -C $(HERE) ARM_OUT=$(ARM_OUT_C4) NG_MAC=0 arm_c3_teile
