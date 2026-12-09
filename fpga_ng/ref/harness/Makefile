# Makefile für den Vektor-Dump-Harness (wird von ../build_ref.sh aufgerufen)
#   make HNAP=<HNAP4PlutoSDR> PREFIX=<ref/prefix> OUT=<Ausgabeverzeichnis>
HNAP   ?= ../../../HNAP4PlutoSDR
PREFIX ?= ../prefix
OUT    ?= ../build/harness
CC     ?= gcc
S      := $(HNAP)/src

HNAP_SRC := $(S)/phy/phy_common.c $(S)/phy/phy_config.c $(S)/phy/phy_bs.c $(S)/phy/phy_ue.c \
            $(S)/mac/mac_channels.c $(S)/mac/mac_messages.c $(S)/mac/mac_common.c \
            $(S)/mac/mac_fragmentation.c $(S)/mac/tap_dev.c $(S)/mac/mac_ue.c $(S)/mac/mac_bs.c \
            $(S)/platform/platform_simulation.c $(S)/util/log.c $(S)/util/ringbuf.c

# wie CMakeLists.txt (C11/gnu11, USE_SIM wie test_cfo_estimation), -fcommon wegen phy_config.h
CFLAGS  := -std=gnu11 -O2 -g -fcommon -DUSE_SIM \
           -I$(HNAP) -I$(S) -I$(S)/mac -I$(S)/phy -I$(S)/platform -I$(S)/runtime -I$(S)/util \
           -I$(PREFIX)/include
WRAPS   := fec_encode fec_decode_soft interleaver_encode interleaver_decode_soft liquid_repack_bytes \
           scramble_data unscramble_data ofdmframegen_writesymbol ofdmframegen_writesymbol_nopilot \
           ofdmframegen_write_S0a ofdmframegen_write_S0b ofdmframegen_write_S1 ofdmframegen_reset \
           phy_map_dlslot phy_map_dlctrl phy_map_ulslot phy_map_ulctrl \
           ofdmframesync_create ofdmframesync_destroy ofdmframesync_set_cb ofdmframesync_reset \
           ofdmframesync_reset_soft ofdmframesync_set_cfo ofdmframesync_execute \
           ofdmframesync_execute_nopilot ofdmframesync_find_data_start
LDFLAGS := -L$(PREFIX)/lib -Wl,-rpath,$(abspath $(PREFIX))/lib $(foreach w,$(WRAPS),-Wl,--wrap=$(w))
LIBS    := -lliquid -lfec -lconfig -lm -lpthread

all: $(OUT)/hnap_vecdump

$(OUT)/hnap_vecdump: hnap_vecdump.c $(HNAP_SRC) Makefile
	mkdir -p $(OUT)
	$(CC) $(CFLAGS) -Wall -Wno-unused-variable -Wno-unused-but-set-variable -o $@.tmp hnap_vecdump.c $(HNAP_SRC) $(LDFLAGS) $(LIBS)
	mv -f $@.tmp $@

clean:
	rm -f $(OUT)/hnap_vecdump
