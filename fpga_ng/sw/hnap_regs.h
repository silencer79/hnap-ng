/* hnap_regs.h - PS/PL-Naht der HNAP-PHY (ARCHITEKTUR.md §8)
 *
 * ERZEUGT von sw/tools/gen_regs_h.py aus ng_regs.yaml - nicht von Hand aendern.
 * Offsets sind Byte-Offsets ab HNAP_BASE; alle Zugriffe 32 bit, Little-Endian.
 */
#ifndef HNAP_REGS_H
#define HNAP_REGS_H

#include <stdint.h>

#define HNAP_BASE                 0x43C00000u
#define HNAP_SIZE                 0x00040000u

/* Feldzugriff: HNAP_FLD_GET(v, HNAP_CTRL_TB_RUN), HNAP_FLD_PREP(HNAP_SCHED_SCHED_SYM, 40) */
#define HNAP_FLD_GET(v, f)        ((uint32_t)(((uint32_t)(v) & f##_MASK) >> f##_LSB))
#define HNAP_FLD_PREP(f, x)       ((uint32_t)(((uint32_t)(x) << f##_LSB) & f##_MASK))

/* ---- Adressfenster (ARCH §8.1) ---- */
#define HNAP_WIN_REG_OFFSET           0x00000u
#define HNAP_WIN_REG_SIZE             0x01000u
#define HNAP_WIN_SYMTAB_OFFSET        0x01000u
#define HNAP_WIN_SYMTAB_SIZE          0x01000u
#define HNAP_WIN_TXMEM_OFFSET         0x02000u
#define HNAP_WIN_TXMEM_SIZE           0x01000u
#define HNAP_WIN_SPITZE_OFFSET        0x04000u
#define HNAP_WIN_SPITZE_SIZE          0x01000u
#define HNAP_WIN_VORVERZ_OFFSET       0x05000u
#define HNAP_WIN_VORVERZ_SIZE         0x01000u
#define HNAP_WIN_RXRING_OFFSET        0x10000u
#define HNAP_WIN_RXRING_SIZE          0x08000u
#define HNAP_WIN_TXRING_OFFSET        0x18000u
#define HNAP_WIN_TXRING_SIZE          0x08000u

/* ---- TXMEM: Byte i des Transportblocks steht in Bits [8*(i%4)+7 : 8*(i%4)] von Wort i/4 ---- */
#define HNAP_TXMEM_PARITY_STRIDE  0x800u
#define HNAP_TXMEM_SLOT_STRIDE    0x200u
#define HNAP_TXMEM_OFFSET(par, slot) \
    (HNAP_WIN_TXMEM_OFFSET + (uint32_t)(par) * HNAP_TXMEM_PARITY_STRIDE + (uint32_t)(slot) * HNAP_TXMEM_SLOT_STRIDE)
#define HNAP_TBS_COUNT            15u
#define HNAP_TBS_BYTES_INIT       { 26, 43, 65, 86, 97, 130, 173, 195, 216, 260, 292, 325, 346, 390, 433 }   /* Stufe 0..14, inkl. CRC16 */

/* ---- Register (ARCH §8.2) ---- */

#define HNAP_REG_ID                           0x000u   /* RO */
#define HNAP_ID_RESET                         0x484E4150u
#define HNAP_ID_ID_LSB                           0u
#define HNAP_ID_ID_WIDTH                         32u
#define HNAP_ID_ID_MASK                          0xFFFFFFFFu

#define HNAP_REG_VERSION                      0x004u   /* RO */
#define HNAP_VERSION_RESET                    0x00060000u
#define HNAP_VERSION_BUILD_LSB                   0u
#define HNAP_VERSION_BUILD_WIDTH                 16u
#define HNAP_VERSION_BUILD_MASK                  0x0000FFFFu
#define HNAP_VERSION_MINOR_LSB                   16u
#define HNAP_VERSION_MINOR_WIDTH                 8u
#define HNAP_VERSION_MINOR_MASK                  0x00FF0000u
#define HNAP_VERSION_MAJOR_LSB                   24u
#define HNAP_VERSION_MAJOR_WIDTH                 8u
#define HNAP_VERSION_MAJOR_MASK                  0xFF000000u

#define HNAP_REG_FEATURES                     0x008u   /* RO */
#define HNAP_FEATURES_RESET                   0x00000000u
#define HNAP_FEATURES_TX_LSB                     0u
#define HNAP_FEATURES_TX_WIDTH                   1u
#define HNAP_FEATURES_TX_MASK                    0x00000001u
#define HNAP_FEATURES_RX_LSB                     1u
#define HNAP_FEATURES_RX_WIDTH                   1u
#define HNAP_FEATURES_RX_MASK                    0x00000002u
#define HNAP_FEATURES_FEC_JOB_LSB                2u
#define HNAP_FEATURES_FEC_JOB_WIDTH              1u
#define HNAP_FEATURES_FEC_JOB_MASK               0x00000004u
#define HNAP_FEATURES_RINGS_LSB                  3u
#define HNAP_FEATURES_RINGS_WIDTH                1u
#define HNAP_FEATURES_RINGS_MASK                 0x00000008u
#define HNAP_FEATURES_LOOP_LSB                   4u
#define HNAP_FEATURES_LOOP_WIDTH                 1u
#define HNAP_FEATURES_LOOP_MASK                  0x00000010u
#define HNAP_FEATURES_NG_LSB                     5u
#define HNAP_FEATURES_NG_WIDTH                   1u
#define HNAP_FEATURES_NG_MASK                    0x00000020u
#define HNAP_FEATURES_TRACE_LSB                  6u
#define HNAP_FEATURES_TRACE_WIDTH                1u
#define HNAP_FEATURES_TRACE_MASK                 0x00000040u
#define HNAP_FEATURES_SW_LSB                     7u
#define HNAP_FEATURES_SW_WIDTH                   1u
#define HNAP_FEATURES_SW_MASK                    0x00000080u
#define HNAP_FEATURES_TON_HARQ_LSB               8u
#define HNAP_FEATURES_TON_HARQ_WIDTH             1u
#define HNAP_FEATURES_TON_HARQ_MASK              0x00000100u
#define HNAP_FEATURES_STELL_LSB                  9u
#define HNAP_FEATURES_STELL_WIDTH                1u
#define HNAP_FEATURES_STELL_MASK                 0x00000200u
#define HNAP_FEATURES_C3_LSB                     10u
#define HNAP_FEATURES_C3_WIDTH                   1u
#define HNAP_FEATURES_C3_MASK                    0x00000400u
#define HNAP_FEATURES_SPITZE_LSB                 11u
#define HNAP_FEATURES_SPITZE_WIDTH               1u
#define HNAP_FEATURES_SPITZE_MASK                0x00000800u
#define HNAP_FEATURES_VORVERZ_LSB                12u
#define HNAP_FEATURES_VORVERZ_WIDTH              1u
#define HNAP_FEATURES_VORVERZ_MASK               0x00001000u

#define HNAP_REG_SCRATCH                      0x00Cu   /* RW */
#define HNAP_SCRATCH_RESET                    0x00000000u
#define HNAP_SCRATCH_SCRATCH_LSB                 0u
#define HNAP_SCRATCH_SCRATCH_WIDTH               32u
#define HNAP_SCRATCH_SCRATCH_MASK                0xFFFFFFFFu

#define HNAP_REG_CTRL                         0x010u   /* RW */
#define HNAP_CTRL_RESET                       0x00000000u
#define HNAP_CTRL_RF_ENABLE_LSB                  0u
#define HNAP_CTRL_RF_ENABLE_WIDTH                1u
#define HNAP_CTRL_RF_ENABLE_MASK                 0x00000001u
#define HNAP_CTRL_TB_RUN_LSB                     1u
#define HNAP_CTRL_TB_RUN_WIDTH                   1u
#define HNAP_CTRL_TB_RUN_MASK                    0x00000002u
#define HNAP_CTRL_TX_ENABLE_LSB                  2u
#define HNAP_CTRL_TX_ENABLE_WIDTH                1u
#define HNAP_CTRL_TX_ENABLE_MASK                 0x00000004u
#define HNAP_CTRL_RX_ENABLE_LSB                  3u
#define HNAP_CTRL_RX_ENABLE_WIDTH                1u
#define HNAP_CTRL_RX_ENABLE_MASK                 0x00000008u
#define HNAP_CTRL_RST_TX_LSB                     8u
#define HNAP_CTRL_RST_TX_WIDTH                   1u
#define HNAP_CTRL_RST_TX_MASK                    0x00000100u
#define HNAP_CTRL_RST_RX_LSB                     9u
#define HNAP_CTRL_RST_RX_WIDTH                   1u
#define HNAP_CTRL_RST_RX_MASK                    0x00000200u
#define HNAP_CTRL_RST_TB_LSB                     10u
#define HNAP_CTRL_RST_TB_WIDTH                   1u
#define HNAP_CTRL_RST_TB_MASK                    0x00000400u
#define HNAP_CTRL_RST_FIFO_LSB                   11u
#define HNAP_CTRL_RST_FIFO_WIDTH                 1u
#define HNAP_CTRL_RST_FIFO_MASK                  0x00000800u

#define HNAP_REG_ROLE                         0x014u   /* RW */
#define HNAP_ROLE_RESET                       0x00000000u
#define HNAP_ROLE_ROLE_TX_LSB                    0u
#define HNAP_ROLE_ROLE_TX_WIDTH                  1u
#define HNAP_ROLE_ROLE_TX_MASK                   0x00000001u
#define HNAP_ROLE_ROLE_RX_LSB                    1u
#define HNAP_ROLE_ROLE_RX_WIDTH                  1u
#define HNAP_ROLE_ROLE_RX_MASK                   0x00000002u

#define HNAP_REG_STATUS                       0x018u   /* RO */
#define HNAP_STATUS_RESET                     0x00000020u
#define HNAP_STATUS_LCLK_ALIVE_LSB               0u
#define HNAP_STATUS_LCLK_ALIVE_WIDTH             1u
#define HNAP_STATUS_LCLK_ALIVE_MASK              0x00000001u
#define HNAP_STATUS_SYNCED_LSB                   1u
#define HNAP_STATUS_SYNCED_WIDTH                 1u
#define HNAP_STATUS_SYNCED_MASK                  0x00000002u
#define HNAP_STATUS_SYNCED_ONCE_LSB              2u
#define HNAP_STATUS_SYNCED_ONCE_WIDTH            1u
#define HNAP_STATUS_SYNCED_ONCE_MASK             0x00000004u
#define HNAP_STATUS_TIMEBASE_LOST_LSB            3u
#define HNAP_STATUS_TIMEBASE_LOST_WIDTH          1u
#define HNAP_STATUS_TIMEBASE_LOST_MASK           0x00000008u
#define HNAP_STATUS_PTT_LSB                      4u
#define HNAP_STATUS_PTT_WIDTH                    1u
#define HNAP_STATUS_PTT_MASK                     0x00000010u
#define HNAP_STATUS_RXQ_EMPTY_LSB                5u
#define HNAP_STATUS_RXQ_EMPTY_WIDTH              1u
#define HNAP_STATUS_RXQ_EMPTY_MASK               0x00000020u
#define HNAP_STATUS_SYNC_STATE_LSB               8u
#define HNAP_STATUS_SYNC_STATE_WIDTH             8u
#define HNAP_STATUS_SYNC_STATE_MASK              0x0000FF00u
#define HNAP_STATUS_S1_TRIES_LSB                 16u
#define HNAP_STATUS_S1_TRIES_WIDTH               8u
#define HNAP_STATUS_S1_TRIES_MASK                0x00FF0000u

#define HNAP_REG_COMPAT                       0x01Cu   /* RW */
#define HNAP_COMPAT_RESET                     0x00000000u
#define HNAP_COMPAT_LAST_CELL_ERASURE_LSB        0u
#define HNAP_COMPAT_LAST_CELL_ERASURE_WIDTH      1u
#define HNAP_COMPAT_LAST_CELL_ERASURE_MASK       0x00000001u
#define HNAP_COMPAT_TX_WRAP_LSB                  1u
#define HNAP_COMPAT_TX_WRAP_WIDTH                1u
#define HNAP_COMPAT_TX_WRAP_MASK                 0x00000002u
#define HNAP_COMPAT_UE_NO_CLEAR_LSB              2u
#define HNAP_COMPAT_UE_NO_CLEAR_WIDTH            1u
#define HNAP_COMPAT_UE_NO_CLEAR_MASK             0x00000004u
#define HNAP_COMPAT_RACH_DROP_K68_LSB            3u
#define HNAP_COMPAT_RACH_DROP_K68_WIDTH          1u
#define HNAP_COMPAT_RACH_DROP_K68_MASK           0x00000008u
#define HNAP_COMPAT_PTT_GAP_LSB                  4u
#define HNAP_COMPAT_PTT_GAP_WIDTH                1u
#define HNAP_COMPAT_PTT_GAP_MASK                 0x00000010u
#define HNAP_COMPAT_NCO_EXTRA_STEP_LSB           5u
#define HNAP_COMPAT_NCO_EXTRA_STEP_WIDTH         1u
#define HNAP_COMPAT_NCO_EXTRA_STEP_MASK          0x00000020u
#define HNAP_COMPAT_DL_BLANK_IDLE_LSB            8u
#define HNAP_COMPAT_DL_BLANK_IDLE_WIDTH          1u
#define HNAP_COMPAT_DL_BLANK_IDLE_MASK           0x00000100u

#define HNAP_REG_RXSEL                        0x020u   /* RW */
#define HNAP_RXSEL_RESET                      0x00000000u
#define HNAP_RXSEL_RX_SRC_LSB                    0u
#define HNAP_RXSEL_RX_SRC_WIDTH                  2u
#define HNAP_RXSEL_RX_SRC_MASK                   0x00000003u
#define HNAP_RXSEL_INJECT_STALL_LSB              4u
#define HNAP_RXSEL_INJECT_STALL_WIDTH            1u
#define HNAP_RXSEL_INJECT_STALL_MASK             0x00000010u

#define HNAP_REG_LOOP_DELAY                   0x024u   /* RW */
#define HNAP_LOOP_DELAY_RESET                 0x00000000u
#define HNAP_LOOP_DELAY_DELAY_LSB                0u
#define HNAP_LOOP_DELAY_DELAY_WIDTH              12u
#define HNAP_LOOP_DELAY_DELAY_MASK               0x00000FFFu

#define HNAP_REG_LOOP_CFO                     0x028u   /* RW */
#define HNAP_LOOP_CFO_RESET                   0x00000000u
#define HNAP_LOOP_CFO_DTHETA_LSB                 0u
#define HNAP_LOOP_CFO_DTHETA_WIDTH               32u
#define HNAP_LOOP_CFO_DTHETA_MASK                0xFFFFFFFFu

#define HNAP_REG_LOOP_GAIN                    0x02Cu   /* RW */
#define HNAP_LOOP_GAIN_RESET                  0x00000000u
#define HNAP_LOOP_GAIN_SHIFT_LSB                 0u
#define HNAP_LOOP_GAIN_SHIFT_WIDTH               4u
#define HNAP_LOOP_GAIN_SHIFT_MASK                0x0000000Fu
#define HNAP_LOOP_GAIN_NOISE_LSB                 8u
#define HNAP_LOOP_GAIN_NOISE_WIDTH               8u
#define HNAP_LOOP_GAIN_NOISE_MASK                0x0000FF00u

#define HNAP_REG_RATE_SHIFT                   0x030u   /* RW */
#define HNAP_RATE_SHIFT_RESET                 0x00000000u
#define HNAP_RATE_SHIFT_RX_LSB                   0u
#define HNAP_RATE_SHIFT_RX_WIDTH                 5u
#define HNAP_RATE_SHIFT_RX_MASK                  0x0000001Fu
#define HNAP_RATE_SHIFT_TX_LSB                   8u
#define HNAP_RATE_SHIFT_TX_WIDTH                 5u
#define HNAP_RATE_SHIFT_TX_MASK                  0x00001F00u

#define HNAP_REG_IRQ_STATUS                   0x040u   /* W1C */
#define HNAP_IRQ_STATUS_RESET                 0x00000000u
#define HNAP_IRQ_STATUS_SF_TICK_LSB              0u
#define HNAP_IRQ_STATUS_SF_TICK_WIDTH            1u
#define HNAP_IRQ_STATUS_SF_TICK_MASK             0x00000001u
#define HNAP_IRQ_STATUS_RXQ_NE_LSB               1u
#define HNAP_IRQ_STATUS_RXQ_NE_WIDTH             1u
#define HNAP_IRQ_STATUS_RXQ_NE_MASK              0x00000002u
#define HNAP_IRQ_STATUS_DLCTRL_LSB               2u
#define HNAP_IRQ_STATUS_DLCTRL_WIDTH             1u
#define HNAP_IRQ_STATUS_DLCTRL_MASK              0x00000004u
#define HNAP_IRQ_STATUS_RACH_LSB                 3u
#define HNAP_IRQ_STATUS_RACH_WIDTH               1u
#define HNAP_IRQ_STATUS_RACH_MASK                0x00000008u
#define HNAP_IRQ_STATUS_SYNC_GAIN_LSB            4u
#define HNAP_IRQ_STATUS_SYNC_GAIN_WIDTH          1u
#define HNAP_IRQ_STATUS_SYNC_GAIN_MASK           0x00000010u
#define HNAP_IRQ_STATUS_SYNC_LOSS_LSB            5u
#define HNAP_IRQ_STATUS_SYNC_LOSS_WIDTH          1u
#define HNAP_IRQ_STATUS_SYNC_LOSS_MASK           0x00000020u
#define HNAP_IRQ_STATUS_LATE_LSB                 6u
#define HNAP_IRQ_STATUS_LATE_WIDTH               1u
#define HNAP_IRQ_STATUS_LATE_MASK                0x00000040u
#define HNAP_IRQ_STATUS_ERR_LSB                  7u
#define HNAP_IRQ_STATUS_ERR_WIDTH                1u
#define HNAP_IRQ_STATUS_ERR_MASK                 0x00000080u
#define HNAP_IRQ_STATUS_FEC_DONE_LSB             8u
#define HNAP_IRQ_STATUS_FEC_DONE_WIDTH           1u
#define HNAP_IRQ_STATUS_FEC_DONE_MASK            0x00000100u
#define HNAP_IRQ_STATUS_SMP_TICK_LSB             9u
#define HNAP_IRQ_STATUS_SMP_TICK_WIDTH           1u
#define HNAP_IRQ_STATUS_SMP_TICK_MASK            0x00000200u
#define HNAP_IRQ_STATUS_TRIG_LSB                 10u
#define HNAP_IRQ_STATUS_TRIG_WIDTH               1u
#define HNAP_IRQ_STATUS_TRIG_MASK                0x00000400u

#define HNAP_REG_IRQ_ENABLE                   0x044u   /* RW */
#define HNAP_IRQ_ENABLE_RESET                 0x00000000u
#define HNAP_IRQ_ENABLE_MASK_LSB                 0u
#define HNAP_IRQ_ENABLE_MASK_WIDTH               11u
#define HNAP_IRQ_ENABLE_MASK_MASK                0x000007FFu

#define HNAP_REG_ERR_STATUS                   0x048u   /* W1C */
#define HNAP_ERR_STATUS_RESET                 0x00000000u
#define HNAP_ERR_STATUS_LATE_COMMIT_LSB          0u
#define HNAP_ERR_STATUS_LATE_COMMIT_WIDTH        1u
#define HNAP_ERR_STATUS_LATE_COMMIT_MASK         0x00000001u
#define HNAP_ERR_STATUS_RXQ_OVF_LSB              1u
#define HNAP_ERR_STATUS_RXQ_OVF_WIDTH            1u
#define HNAP_ERR_STATUS_RXQ_OVF_MASK             0x00000002u
#define HNAP_ERR_STATUS_AFIFO_RX_OVF_LSB         2u
#define HNAP_ERR_STATUS_AFIFO_RX_OVF_WIDTH       1u
#define HNAP_ERR_STATUS_AFIFO_RX_OVF_MASK        0x00000004u
#define HNAP_ERR_STATUS_AFIFO_TX_UNF_LSB         3u
#define HNAP_ERR_STATUS_AFIFO_TX_UNF_WIDTH       1u
#define HNAP_ERR_STATUS_AFIFO_TX_UNF_MASK        0x00000008u
#define HNAP_ERR_STATUS_TX_SAT_LSB               4u
#define HNAP_ERR_STATUS_TX_SAT_WIDTH             1u
#define HNAP_ERR_STATUS_TX_SAT_MASK              0x00000010u
#define HNAP_ERR_STATUS_RING_OVR_LSB             5u
#define HNAP_ERR_STATUS_RING_OVR_WIDTH           1u
#define HNAP_ERR_STATUS_RING_OVR_MASK            0x00000020u
#define HNAP_ERR_STATUS_LCLK_STOPPED_LSB         6u
#define HNAP_ERR_STATUS_LCLK_STOPPED_WIDTH       1u
#define HNAP_ERR_STATUS_LCLK_STOPPED_MASK        0x00000040u
#define HNAP_ERR_STATUS_BUDGET_LSB               7u
#define HNAP_ERR_STATUS_BUDGET_WIDTH             1u
#define HNAP_ERR_STATUS_BUDGET_MASK              0x00000080u

#define HNAP_REG_SCHED_SNAP                   0x04Cu   /* RO */
#define HNAP_SCHED_SNAP_RESET                 0x00000000u
#define HNAP_SCHED_SNAP_SMP_LSB                  0u
#define HNAP_SCHED_SNAP_SMP_WIDTH                7u
#define HNAP_SCHED_SNAP_SMP_MASK                 0x0000007Fu
#define HNAP_SCHED_SNAP_SYM_LSB                  8u
#define HNAP_SCHED_SNAP_SYM_WIDTH                6u
#define HNAP_SCHED_SNAP_SYM_MASK                 0x00003F00u
#define HNAP_SCHED_SNAP_SF_LSB                   16u
#define HNAP_SCHED_SNAP_SF_WIDTH                 3u
#define HNAP_SCHED_SNAP_SF_MASK                  0x00070000u
#define HNAP_SCHED_SNAP_FRAME_LSB                20u
#define HNAP_SCHED_SNAP_FRAME_WIDTH              12u
#define HNAP_SCHED_SNAP_FRAME_MASK               0xFFF00000u

#define HNAP_REG_TB_TX                        0x050u   /* RO */
#define HNAP_TB_TX_RESET                      0x00000000u
#define HNAP_TB_TX_SMP_LSB                       0u
#define HNAP_TB_TX_SMP_WIDTH                     7u
#define HNAP_TB_TX_SMP_MASK                      0x0000007Fu
#define HNAP_TB_TX_SYM_LSB                       8u
#define HNAP_TB_TX_SYM_WIDTH                     6u
#define HNAP_TB_TX_SYM_MASK                      0x00003F00u
#define HNAP_TB_TX_SF_LSB                        16u
#define HNAP_TB_TX_SF_WIDTH                      3u
#define HNAP_TB_TX_SF_MASK                       0x00070000u
#define HNAP_TB_TX_FRAME_LSB                     20u
#define HNAP_TB_TX_FRAME_WIDTH                   12u
#define HNAP_TB_TX_FRAME_MASK                    0xFFF00000u

#define HNAP_REG_TB_RX                        0x054u   /* RO */
#define HNAP_TB_RX_RESET                      0x00000000u
#define HNAP_TB_RX_SMP_LSB                       0u
#define HNAP_TB_RX_SMP_WIDTH                     7u
#define HNAP_TB_RX_SMP_MASK                      0x0000007Fu
#define HNAP_TB_RX_SYM_LSB                       8u
#define HNAP_TB_RX_SYM_WIDTH                     6u
#define HNAP_TB_RX_SYM_MASK                      0x00003F00u
#define HNAP_TB_RX_SF_LSB                        16u
#define HNAP_TB_RX_SF_WIDTH                      3u
#define HNAP_TB_RX_SF_MASK                       0x00070000u
#define HNAP_TB_RX_FRAME_LSB                     20u
#define HNAP_TB_RX_FRAME_WIDTH                   12u
#define HNAP_TB_RX_FRAME_MASK                    0xFFF00000u

#define HNAP_REG_T_ABS_LO                     0x058u   /* RO */
#define HNAP_T_ABS_LO_RESET                   0x00000000u
#define HNAP_T_ABS_LO_T_ABS_LO_LSB               0u
#define HNAP_T_ABS_LO_T_ABS_LO_WIDTH             32u
#define HNAP_T_ABS_LO_T_ABS_LO_MASK              0xFFFFFFFFu

#define HNAP_REG_T_ABS_HI                     0x05Cu   /* RO */
#define HNAP_T_ABS_HI_RESET                   0x00000000u
#define HNAP_T_ABS_HI_T_ABS_HI_LSB               0u
#define HNAP_T_ABS_HI_T_ABS_HI_WIDTH             16u
#define HNAP_T_ABS_HI_T_ABS_HI_MASK              0x0000FFFFu

#define HNAP_REG_TB_SET_EPOCH_LO              0x060u   /* RW */
#define HNAP_TB_SET_EPOCH_LO_RESET            0x00000000u
#define HNAP_TB_SET_EPOCH_LO_T_ABS_LO_LSB        0u
#define HNAP_TB_SET_EPOCH_LO_T_ABS_LO_WIDTH      32u
#define HNAP_TB_SET_EPOCH_LO_T_ABS_LO_MASK       0xFFFFFFFFu

#define HNAP_REG_TB_SET_EPOCH_HI              0x064u   /* WO */
#define HNAP_TB_SET_EPOCH_HI_RESET            0x00000000u
#define HNAP_TB_SET_EPOCH_HI_T_ABS_HI_LSB        0u
#define HNAP_TB_SET_EPOCH_HI_T_ABS_HI_WIDTH      16u
#define HNAP_TB_SET_EPOCH_HI_T_ABS_HI_MASK       0x0000FFFFu

#define HNAP_REG_RX_OFFSET_SMP                0x068u   /* RW */
#define HNAP_RX_OFFSET_SMP_RESET              0x00000000u
#define HNAP_RX_OFFSET_SMP_OFFSET_LSB            0u
#define HNAP_RX_OFFSET_SMP_OFFSET_WIDTH          16u
#define HNAP_RX_OFFSET_SMP_OFFSET_MASK           0x0000FFFFu

#define HNAP_REG_UL_OFFSET_SMP                0x06Cu   /* RW */
#define HNAP_UL_OFFSET_SMP_RESET              0x00000000u
#define HNAP_UL_OFFSET_SMP_OFFSET_LSB            0u
#define HNAP_UL_OFFSET_SMP_OFFSET_WIDTH          16u
#define HNAP_UL_OFFSET_SMP_OFFSET_MASK           0x0000FFFFu

#define HNAP_REG_TIMING_ADVANCE               0x070u   /* RW */
#define HNAP_TIMING_ADVANCE_RESET             0x00000000u
#define HNAP_TIMING_ADVANCE_TA_LSB               0u
#define HNAP_TIMING_ADVANCE_TA_WIDTH             13u
#define HNAP_TIMING_ADVANCE_TA_MASK              0x00001FFFu

#define HNAP_REG_SCHED                        0x074u   /* RW */
#define HNAP_SCHED_RESET                      0x00880228u
#define HNAP_SCHED_SCHED_SYM_LSB                 0u
#define HNAP_SCHED_SCHED_SYM_WIDTH               6u
#define HNAP_SCHED_SCHED_SYM_MASK                0x0000003Fu
#define HNAP_SCHED_LATCH_LEAD_LSB                8u
#define HNAP_SCHED_LATCH_LEAD_WIDTH              4u
#define HNAP_SCHED_LATCH_LEAD_MASK               0x00000F00u
#define HNAP_SCHED_SMP_TICK_N_LSB                16u
#define HNAP_SCHED_SMP_TICK_N_WIDTH              13u
#define HNAP_SCHED_SMP_TICK_N_MASK               0x1FFF0000u

#define HNAP_REG_PTT                          0x078u   /* RW */
#define HNAP_PTT_RESET                        0x00000000u
#define HNAP_PTT_LEAD_LSB                        0u
#define HNAP_PTT_LEAD_WIDTH                      12u
#define HNAP_PTT_LEAD_MASK                       0x00000FFFu
#define HNAP_PTT_TAIL_LSB                        12u
#define HNAP_PTT_TAIL_WIDTH                      12u
#define HNAP_PTT_TAIL_MASK                       0x00FFF000u
#define HNAP_PTT_POL_LSB                         24u
#define HNAP_PTT_POL_WIDTH                       1u
#define HNAP_PTT_POL_MASK                        0x01000000u
#define HNAP_PTT_FORCE_LSB                       25u
#define HNAP_PTT_FORCE_WIDTH                     1u
#define HNAP_PTT_FORCE_MASK                      0x02000000u
#define HNAP_PTT_SRC_LSB                         26u
#define HNAP_PTT_SRC_WIDTH                       1u
#define HNAP_PTT_SRC_MASK                        0x04000000u

#define HNAP_REG_SYNC_THR                     0x07Cu   /* RW */
#define HNAP_SYNC_THR_RESET                   0x5C297D71u
#define HNAP_SYNC_THR_S0_THR2_LSB                0u
#define HNAP_SYNC_THR_S0_THR2_WIDTH              16u
#define HNAP_SYNC_THR_S0_THR2_MASK               0x0000FFFFu
#define HNAP_SYNC_THR_S1_THR2_LSB                16u
#define HNAP_SYNC_THR_S1_THR2_WIDTH              16u
#define HNAP_SYNC_THR_S1_THR2_MASK               0xFFFF0000u

#define HNAP_REG_UE_RA                        0x084u   /* RW */
#define HNAP_UE_RA_RESET                      0x00000000u
#define HNAP_UE_RA_RING_L_LSB                    0u
#define HNAP_UE_RA_RING_L_WIDTH                  7u
#define HNAP_UE_RA_RING_L_MASK                   0x0000007Fu
#define HNAP_UE_RA_SEND_LSB                      16u
#define HNAP_UE_RA_SEND_WIDTH                    1u
#define HNAP_UE_RA_SEND_MASK                     0x00010000u

#define HNAP_REG_TX_DESC0                     0x0A0u   /* RW */
#define HNAP_TX_DESC0_RESET                   0x00000000u
#define HNAP_TX_DESC0_RV0_LSB                    1u
#define HNAP_TX_DESC0_RV0_WIDTH                  2u
#define HNAP_TX_DESC0_RV0_MASK                   0x00000006u
#define HNAP_TX_DESC0_STUFE0_LSB                 3u
#define HNAP_TX_DESC0_STUFE0_WIDTH               4u
#define HNAP_TX_DESC0_STUFE0_MASK                0x00000078u
#define HNAP_TX_DESC0_VALID0_LSB                 7u
#define HNAP_TX_DESC0_VALID0_WIDTH               1u
#define HNAP_TX_DESC0_VALID0_MASK                0x00000080u
#define HNAP_TX_DESC0_RV1_LSB                    9u
#define HNAP_TX_DESC0_RV1_WIDTH                  2u
#define HNAP_TX_DESC0_RV1_MASK                   0x00000600u
#define HNAP_TX_DESC0_STUFE1_LSB                 11u
#define HNAP_TX_DESC0_STUFE1_WIDTH               4u
#define HNAP_TX_DESC0_STUFE1_MASK                0x00007800u
#define HNAP_TX_DESC0_VALID1_LSB                 15u
#define HNAP_TX_DESC0_VALID1_WIDTH               1u
#define HNAP_TX_DESC0_VALID1_MASK                0x00008000u
#define HNAP_TX_DESC0_RV2_LSB                    17u
#define HNAP_TX_DESC0_RV2_WIDTH                  2u
#define HNAP_TX_DESC0_RV2_MASK                   0x00060000u
#define HNAP_TX_DESC0_STUFE2_LSB                 19u
#define HNAP_TX_DESC0_STUFE2_WIDTH               4u
#define HNAP_TX_DESC0_STUFE2_MASK                0x00780000u
#define HNAP_TX_DESC0_VALID2_LSB                 23u
#define HNAP_TX_DESC0_VALID2_WIDTH               1u
#define HNAP_TX_DESC0_VALID2_MASK                0x00800000u
#define HNAP_TX_DESC0_RV3_LSB                    25u
#define HNAP_TX_DESC0_RV3_WIDTH                  2u
#define HNAP_TX_DESC0_RV3_MASK                   0x06000000u
#define HNAP_TX_DESC0_STUFE3_LSB                 27u
#define HNAP_TX_DESC0_STUFE3_WIDTH               4u
#define HNAP_TX_DESC0_STUFE3_MASK                0x78000000u
#define HNAP_TX_DESC0_VALID3_LSB                 31u
#define HNAP_TX_DESC0_VALID3_WIDTH               1u
#define HNAP_TX_DESC0_VALID3_MASK                0x80000000u

#define HNAP_REG_TX_DESC1                     0x0A4u   /* RW */
#define HNAP_TX_DESC1_RESET                   0x00000000u
#define HNAP_TX_DESC1_RV0_LSB                    1u
#define HNAP_TX_DESC1_RV0_WIDTH                  2u
#define HNAP_TX_DESC1_RV0_MASK                   0x00000006u
#define HNAP_TX_DESC1_STUFE0_LSB                 3u
#define HNAP_TX_DESC1_STUFE0_WIDTH               4u
#define HNAP_TX_DESC1_STUFE0_MASK                0x00000078u
#define HNAP_TX_DESC1_VALID0_LSB                 7u
#define HNAP_TX_DESC1_VALID0_WIDTH               1u
#define HNAP_TX_DESC1_VALID0_MASK                0x00000080u
#define HNAP_TX_DESC1_RV1_LSB                    9u
#define HNAP_TX_DESC1_RV1_WIDTH                  2u
#define HNAP_TX_DESC1_RV1_MASK                   0x00000600u
#define HNAP_TX_DESC1_STUFE1_LSB                 11u
#define HNAP_TX_DESC1_STUFE1_WIDTH               4u
#define HNAP_TX_DESC1_STUFE1_MASK                0x00007800u
#define HNAP_TX_DESC1_VALID1_LSB                 15u
#define HNAP_TX_DESC1_VALID1_WIDTH               1u
#define HNAP_TX_DESC1_VALID1_MASK                0x00008000u
#define HNAP_TX_DESC1_RV2_LSB                    17u
#define HNAP_TX_DESC1_RV2_WIDTH                  2u
#define HNAP_TX_DESC1_RV2_MASK                   0x00060000u
#define HNAP_TX_DESC1_STUFE2_LSB                 19u
#define HNAP_TX_DESC1_STUFE2_WIDTH               4u
#define HNAP_TX_DESC1_STUFE2_MASK                0x00780000u
#define HNAP_TX_DESC1_VALID2_LSB                 23u
#define HNAP_TX_DESC1_VALID2_WIDTH               1u
#define HNAP_TX_DESC1_VALID2_MASK                0x00800000u
#define HNAP_TX_DESC1_RV3_LSB                    25u
#define HNAP_TX_DESC1_RV3_WIDTH                  2u
#define HNAP_TX_DESC1_RV3_MASK                   0x06000000u
#define HNAP_TX_DESC1_STUFE3_LSB                 27u
#define HNAP_TX_DESC1_STUFE3_WIDTH               4u
#define HNAP_TX_DESC1_STUFE3_MASK                0x78000000u
#define HNAP_TX_DESC1_VALID3_LSB                 31u
#define HNAP_TX_DESC1_VALID3_WIDTH               1u
#define HNAP_TX_DESC1_VALID3_MASK                0x80000000u

#define HNAP_REG_COMMIT                       0x0ACu   /* WO */
#define HNAP_COMMIT_RESET                     0x00000000u
#define HNAP_COMMIT_PARITY0_LSB                  0u
#define HNAP_COMMIT_PARITY0_WIDTH                1u
#define HNAP_COMMIT_PARITY0_MASK                 0x00000001u
#define HNAP_COMMIT_PARITY1_LSB                  1u
#define HNAP_COMMIT_PARITY1_WIDTH                1u
#define HNAP_COMMIT_PARITY1_MASK                 0x00000002u

#define HNAP_REG_COMMIT_STATUS                0x0B0u   /* RO */
#define HNAP_COMMIT_STATUS_RESET              0x00000000u
#define HNAP_COMMIT_STATUS_PENDING_LSB           0u
#define HNAP_COMMIT_STATUS_PENDING_WIDTH         2u
#define HNAP_COMMIT_STATUS_PENDING_MASK          0x00000003u
#define HNAP_COMMIT_STATUS_LATE_LSB              2u
#define HNAP_COMMIT_STATUS_LATE_WIDTH            1u
#define HNAP_COMMIT_STATUS_LATE_MASK             0x00000004u
#define HNAP_COMMIT_STATUS_OPEN_LSB              4u
#define HNAP_COMMIT_STATUS_OPEN_WIDTH            2u
#define HNAP_COMMIT_STATUS_OPEN_MASK             0x00000030u
#define HNAP_COMMIT_STATUS_CNT_LATE_LSB          8u
#define HNAP_COMMIT_STATUS_CNT_LATE_WIDTH        8u
#define HNAP_COMMIT_STATUS_CNT_LATE_MASK         0x0000FF00u

#define HNAP_REG_UE_DLCTRL                    0x0B4u   /* RO */
#define HNAP_UE_DLCTRL_RESET                  0x00000000u
#define HNAP_UE_DLCTRL_DL_LSB                    0u
#define HNAP_UE_DLCTRL_DL_WIDTH                  8u
#define HNAP_UE_DLCTRL_DL_MASK                   0x000000FFu
#define HNAP_UE_DLCTRL_UL_LSB                    8u
#define HNAP_UE_DLCTRL_UL_WIDTH                  4u
#define HNAP_UE_DLCTRL_UL_MASK                   0x00000F00u
#define HNAP_UE_DLCTRL_ULCTRL_LSB                12u
#define HNAP_UE_DLCTRL_ULCTRL_WIDTH              2u
#define HNAP_UE_DLCTRL_ULCTRL_MASK               0x00003000u
#define HNAP_UE_DLCTRL_CRC_OK_LSB                16u
#define HNAP_UE_DLCTRL_CRC_OK_WIDTH              1u
#define HNAP_UE_DLCTRL_CRC_OK_MASK               0x00010000u
#define HNAP_UE_DLCTRL_SF_LSB                    24u
#define HNAP_UE_DLCTRL_SF_WIDTH                  3u
#define HNAP_UE_DLCTRL_SF_MASK                   0x07000000u

#define HNAP_REG_RXQ_LEVEL                    0x0C4u   /* RO */
#define HNAP_RXQ_LEVEL_RESET                  0x00000000u
#define HNAP_RXQ_LEVEL_LEVEL_LSB                 0u
#define HNAP_RXQ_LEVEL_LEVEL_WIDTH               13u
#define HNAP_RXQ_LEVEL_LEVEL_MASK                0x00001FFFu

#define HNAP_REG_RXQ_DATA                     0x0C8u   /* RO */
#define HNAP_RXQ_DATA_RESET                   0x00000000u
#define HNAP_RXQ_DATA_DATA_LSB                   0u
#define HNAP_RXQ_DATA_DATA_WIDTH                 32u
#define HNAP_RXQ_DATA_DATA_MASK                  0xFFFFFFFFu

#define HNAP_REG_RING_CTRL                    0x0D0u   /* RW */
#define HNAP_RING_CTRL_RESET                  0x00000000u
#define HNAP_RING_CTRL_FREEZE_LSB                0u
#define HNAP_RING_CTRL_FREEZE_WIDTH              1u
#define HNAP_RING_CTRL_FREEZE_MASK               0x00000001u
#define HNAP_RING_CTRL_TRIGGER_LSB               1u
#define HNAP_RING_CTRL_TRIGGER_WIDTH             3u
#define HNAP_RING_CTRL_TRIGGER_MASK              0x0000000Eu
#define HNAP_RING_CTRL_TX_RING_PLAY_LSB          4u
#define HNAP_RING_CTRL_TX_RING_PLAY_WIDTH        1u
#define HNAP_RING_CTRL_TX_RING_PLAY_MASK         0x00000010u

#define HNAP_REG_RING_WPTR                    0x0D4u   /* RO */
#define HNAP_RING_WPTR_RESET                  0x00000000u
#define HNAP_RING_WPTR_WPTR_LSB                  0u
#define HNAP_RING_WPTR_WPTR_WIDTH                13u
#define HNAP_RING_WPTR_WPTR_MASK                 0x00001FFFu
#define HNAP_RING_WPTR_T_ABS_LO_LSB              16u
#define HNAP_RING_WPTR_T_ABS_LO_WIDTH            16u
#define HNAP_RING_WPTR_T_ABS_LO_MASK             0xFFFF0000u

#define HNAP_REG_TRACE_SEL                    0x0DCu   /* RW */
#define HNAP_TRACE_SEL_RESET                  0x00000000u
#define HNAP_TRACE_SEL_SEL_LSB                   0u
#define HNAP_TRACE_SEL_SEL_WIDTH                 8u
#define HNAP_TRACE_SEL_SEL_MASK                  0x000000FFu

#define HNAP_REG_SYNC_CFO                     0x0E0u   /* RO */
#define HNAP_SYNC_CFO_RESET                   0x00000000u
#define HNAP_SYNC_CFO_DTHETA_LSB                 0u
#define HNAP_SYNC_CFO_DTHETA_WIDTH               32u
#define HNAP_SYNC_CFO_DTHETA_MASK                0xFFFFFFFFu

#define HNAP_REG_SYNC_RSSI_E                  0x0E4u   /* RO */
#define HNAP_SYNC_RSSI_E_RESET                0x00000000u
#define HNAP_SYNC_RSSI_E_E_37_6_LSB              0u
#define HNAP_SYNC_RSSI_E_E_37_6_WIDTH            32u
#define HNAP_SYNC_RSSI_E_E_37_6_MASK             0xFFFFFFFFu

#define HNAP_REG_SYNC_T                       0x0E8u   /* RO */
#define HNAP_SYNC_T_RESET                     0x00000000u
#define HNAP_SYNC_T_T_ABS_LO_LSB                 0u
#define HNAP_SYNC_T_T_ABS_LO_WIDTH               32u
#define HNAP_SYNC_T_T_ABS_LO_MASK                0xFFFFFFFFu

#define HNAP_REG_LAT_LOOP                     0x0ECu   /* RO */
#define HNAP_LAT_LOOP_RESET                   0x00000000u
#define HNAP_LAT_LOOP_SAMPLES_LSB                0u
#define HNAP_LAT_LOOP_SAMPLES_WIDTH              32u
#define HNAP_LAT_LOOP_SAMPLES_MASK               0xFFFFFFFFu

#define HNAP_REG_CNT_SOND                     0x0F0u   /* RO */
#define HNAP_CNT_SOND_RESET                   0x00000000u
#define HNAP_CNT_SOND_CNT_LSB                    0u
#define HNAP_CNT_SOND_CNT_WIDTH                  32u
#define HNAP_CNT_SOND_CNT_MASK                   0xFFFFFFFFu

#define HNAP_REG_CNT_KTX_NEU                  0x0F4u   /* RO */
#define HNAP_CNT_KTX_NEU_RESET                0x00000000u
#define HNAP_CNT_KTX_NEU_CNT_LSB                 0u
#define HNAP_CNT_KTX_NEU_CNT_WIDTH               32u
#define HNAP_CNT_KTX_NEU_CNT_MASK                0xFFFFFFFFu

#define HNAP_REG_CNT_CRC_OK_DATA              0x100u   /* RO */
#define HNAP_CNT_CRC_OK_DATA_RESET            0x00000000u
#define HNAP_CNT_CRC_OK_DATA_CNT_LSB             0u
#define HNAP_CNT_CRC_OK_DATA_CNT_WIDTH           32u
#define HNAP_CNT_CRC_OK_DATA_CNT_MASK            0xFFFFFFFFu

#define HNAP_REG_CNT_CRC_BAD_DATA             0x104u   /* RO */
#define HNAP_CNT_CRC_BAD_DATA_RESET           0x00000000u
#define HNAP_CNT_CRC_BAD_DATA_CNT_LSB            0u
#define HNAP_CNT_CRC_BAD_DATA_CNT_WIDTH          32u
#define HNAP_CNT_CRC_BAD_DATA_CNT_MASK           0xFFFFFFFFu

#define HNAP_REG_CNT_CRC_OK_SYNCINFO          0x110u   /* RO */
#define HNAP_CNT_CRC_OK_SYNCINFO_RESET        0x00000000u
#define HNAP_CNT_CRC_OK_SYNCINFO_CNT_LSB         0u
#define HNAP_CNT_CRC_OK_SYNCINFO_CNT_WIDTH       32u
#define HNAP_CNT_CRC_OK_SYNCINFO_CNT_MASK        0xFFFFFFFFu

#define HNAP_REG_CNT_CRC_BAD_SYNCINFO         0x114u   /* RO */
#define HNAP_CNT_CRC_BAD_SYNCINFO_RESET       0x00000000u
#define HNAP_CNT_CRC_BAD_SYNCINFO_CNT_LSB        0u
#define HNAP_CNT_CRC_BAD_SYNCINFO_CNT_WIDTH      32u
#define HNAP_CNT_CRC_BAD_SYNCINFO_CNT_MASK       0xFFFFFFFFu

#define HNAP_REG_CNT_CRC_OK_RACH              0x118u   /* RO */
#define HNAP_CNT_CRC_OK_RACH_RESET            0x00000000u
#define HNAP_CNT_CRC_OK_RACH_CNT_LSB             0u
#define HNAP_CNT_CRC_OK_RACH_CNT_WIDTH           32u
#define HNAP_CNT_CRC_OK_RACH_CNT_MASK            0xFFFFFFFFu

#define HNAP_REG_CNT_CRC_BAD_RACH             0x11Cu   /* RO */
#define HNAP_CNT_CRC_BAD_RACH_RESET           0x00000000u
#define HNAP_CNT_CRC_BAD_RACH_CNT_LSB            0u
#define HNAP_CNT_CRC_BAD_RACH_CNT_WIDTH          32u
#define HNAP_CNT_CRC_BAD_RACH_CNT_MASK           0xFFFFFFFFu

#define HNAP_REG_CNT_SYNC                     0x120u   /* RO */
#define HNAP_CNT_SYNC_RESET                   0x00000000u
#define HNAP_CNT_SYNC_CNT_LSB                    0u
#define HNAP_CNT_SYNC_CNT_WIDTH                  32u
#define HNAP_CNT_SYNC_CNT_MASK                   0xFFFFFFFFu

#define HNAP_REG_CNT_RACH                     0x124u   /* RO */
#define HNAP_CNT_RACH_RESET                   0x00000000u
#define HNAP_CNT_RACH_CNT_LSB                    0u
#define HNAP_CNT_RACH_CNT_WIDTH                  32u
#define HNAP_CNT_RACH_CNT_MASK                   0xFFFFFFFFu

#define HNAP_REG_CNT_LATE                     0x128u   /* RO */
#define HNAP_CNT_LATE_RESET                   0x00000000u
#define HNAP_CNT_LATE_CNT_LSB                    0u
#define HNAP_CNT_LATE_CNT_WIDTH                  32u
#define HNAP_CNT_LATE_CNT_MASK                   0xFFFFFFFFu

#define HNAP_REG_CNT_COMMIT_DROP              0x12Cu   /* RO */
#define HNAP_CNT_COMMIT_DROP_RESET            0x00000000u
#define HNAP_CNT_COMMIT_DROP_CNT_LSB             0u
#define HNAP_CNT_COMMIT_DROP_CNT_WIDTH           32u
#define HNAP_CNT_COMMIT_DROP_CNT_MASK            0xFFFFFFFFu

#define HNAP_REG_CNT_RXQ_OVF                  0x130u   /* RO */
#define HNAP_CNT_RXQ_OVF_RESET                0x00000000u
#define HNAP_CNT_RXQ_OVF_CNT_LSB                 0u
#define HNAP_CNT_RXQ_OVF_CNT_WIDTH               32u
#define HNAP_CNT_RXQ_OVF_CNT_MASK                0xFFFFFFFFu

#define HNAP_REG_CNT_AFIFO_ERR                0x134u   /* RO */
#define HNAP_CNT_AFIFO_ERR_RESET              0x00000000u
#define HNAP_CNT_AFIFO_ERR_CNT_LSB               0u
#define HNAP_CNT_AFIFO_ERR_CNT_WIDTH             32u
#define HNAP_CNT_AFIFO_ERR_CNT_MASK              0xFFFFFFFFu

#define HNAP_REG_CNT_TX_SAT                   0x138u   /* RO */
#define HNAP_CNT_TX_SAT_RESET                 0x00000000u
#define HNAP_CNT_TX_SAT_CNT_LSB                  0u
#define HNAP_CNT_TX_SAT_CNT_WIDTH                32u
#define HNAP_CNT_TX_SAT_CNT_MASK                 0xFFFFFFFFu

#define HNAP_REG_STAT_LCLK_HZ                 0x140u   /* RO */
#define HNAP_STAT_LCLK_HZ_RESET               0x00000000u
#define HNAP_STAT_LCLK_HZ_EDGES_LSB              0u
#define HNAP_STAT_LCLK_HZ_EDGES_WIDTH            32u
#define HNAP_STAT_LCLK_HZ_EDGES_MASK             0xFFFFFFFFu

#define HNAP_REG_STAT_STROBE                  0x144u   /* RO */
#define HNAP_STAT_STROBE_RESET                0x00000000u
#define HNAP_STAT_STROBE_ADC_PERIOD_LSB          0u
#define HNAP_STAT_STROBE_ADC_PERIOD_WIDTH        8u
#define HNAP_STAT_STROBE_ADC_PERIOD_MASK         0x000000FFu
#define HNAP_STAT_STROBE_DAC_PERIOD_LSB          8u
#define HNAP_STAT_STROBE_DAC_PERIOD_WIDTH        8u
#define HNAP_STAT_STROBE_DAC_PERIOD_MASK         0x0000FF00u
#define HNAP_STAT_STROBE_PHASE_LSB               16u
#define HNAP_STAT_STROBE_PHASE_WIDTH             2u
#define HNAP_STAT_STROBE_PHASE_MASK              0x00030000u

#define HNAP_REG_SYNC_CFO_ROH                 0x148u   /* RO */
#define HNAP_SYNC_CFO_ROH_RESET               0x00000000u
#define HNAP_SYNC_CFO_ROH_DTHETA_LSB             0u
#define HNAP_SYNC_CFO_ROH_DTHETA_WIDTH           32u
#define HNAP_SYNC_CFO_ROH_DTHETA_MASK            0xFFFFFFFFu

#define HNAP_REG_NG_KTX_CFG                   0x14Cu   /* RW */
#define HNAP_NG_KTX_CFG_RESET                 0x00000020u
#define HNAP_NG_KTX_CFG_MITTELN_LSB              0u
#define HNAP_NG_KTX_CFG_MITTELN_WIDTH            1u
#define HNAP_NG_KTX_CFG_MITTELN_MASK             0x00000001u
#define HNAP_NG_KTX_CFG_KTX_BS_LSB               1u
#define HNAP_NG_KTX_CFG_KTX_BS_WIDTH             1u
#define HNAP_NG_KTX_CFG_KTX_BS_MASK              0x00000002u
#define HNAP_NG_KTX_CFG_PU_MITTE_LSB             2u
#define HNAP_NG_KTX_CFG_PU_MITTE_WIDTH           1u
#define HNAP_NG_KTX_CFG_PU_MITTE_MASK            0x00000004u
#define HNAP_NG_KTX_CFG_SH_MAX_LSB               4u
#define HNAP_NG_KTX_CFG_SH_MAX_WIDTH             2u
#define HNAP_NG_KTX_CFG_SH_MAX_MASK              0x00000030u
#define HNAP_NG_KTX_CFG_TAU_SPRUNG_LSB           8u
#define HNAP_NG_KTX_CFG_TAU_SPRUNG_WIDTH         4u
#define HNAP_NG_KTX_CFG_TAU_SPRUNG_MASK          0x00000F00u

#define HNAP_REG_NG_CFG                       0x150u   /* RW */
#define HNAP_NG_CFG_RESET                     0x00000000u
#define HNAP_NG_CFG_BC_STUFE_LSB                 0u
#define HNAP_NG_CFG_BC_STUFE_WIDTH               4u
#define HNAP_NG_CFG_BC_STUFE_MASK                0x0000000Fu
#define HNAP_NG_CFG_SW_EN_LSB                    4u
#define HNAP_NG_CFG_SW_EN_WIDTH                  1u
#define HNAP_NG_CFG_SW_EN_MASK                   0x00000010u
#define HNAP_NG_CFG_HARQ_EN_LSB                  5u
#define HNAP_NG_CFG_HARQ_EN_WIDTH                1u
#define HNAP_NG_CFG_HARQ_EN_MASK                 0x00000020u
#define HNAP_NG_CFG_TON_EN_LSB                   6u
#define HNAP_NG_CFG_TON_EN_WIDTH                 1u
#define HNAP_NG_CFG_TON_EN_MASK                  0x00000040u
#define HNAP_NG_CFG_WIN_EN_LSB                   8u
#define HNAP_NG_CFG_WIN_EN_WIDTH                 1u
#define HNAP_NG_CFG_WIN_EN_MASK                  0x00000100u
#define HNAP_NG_CFG_TXLP_EN_LSB                  9u
#define HNAP_NG_CFG_TXLP_EN_WIDTH                1u
#define HNAP_NG_CFG_TXLP_EN_MASK                 0x00000200u

#define HNAP_REG_NG_SYNC                      0x154u   /* RW */
#define HNAP_NG_SYNC_RESET                    0x00010410u
#define HNAP_NG_SYNC_HALT_LSB                    0u
#define HNAP_NG_SYNC_HALT_WIDTH                  5u
#define HNAP_NG_SYNC_HALT_MASK                   0x0000001Fu
#define HNAP_NG_SYNC_FENSTER_LSB                 8u
#define HNAP_NG_SYNC_FENSTER_WIDTH               6u
#define HNAP_NG_SYNC_FENSTER_MASK                0x00003F00u
#define HNAP_NG_SYNC_RA_VORW_LSB                 16u
#define HNAP_NG_SYNC_RA_VORW_WIDTH               1u
#define HNAP_NG_SYNC_RA_VORW_MASK                0x00010000u
#define HNAP_NG_SYNC_NEU_LSB                     31u
#define HNAP_NG_SYNC_NEU_WIDTH                   1u
#define HNAP_NG_SYNC_NEU_MASK                    0x80000000u

#define HNAP_REG_SYNC_ST                      0x158u   /* RO */
#define HNAP_SYNC_ST_RESET                    0x00000000u
#define HNAP_SYNC_ST_FREI_LSB                    0u
#define HNAP_SYNC_ST_FREI_WIDTH                  5u
#define HNAP_SYNC_ST_FREI_MASK                   0x0000001Fu
#define HNAP_SYNC_ST_ZUSTAND_LSB                 5u
#define HNAP_SYNC_ST_ZUSTAND_WIDTH               3u
#define HNAP_SYNC_ST_ZUSTAND_MASK                0x000000E0u
#define HNAP_SYNC_ST_DT_LSB                      8u
#define HNAP_SYNC_ST_DT_WIDTH                    8u
#define HNAP_SYNC_ST_DT_MASK                     0x0000FF00u
#define HNAP_SYNC_ST_DT_ABGEL_LSB                16u
#define HNAP_SYNC_ST_DT_ABGEL_WIDTH              8u
#define HNAP_SYNC_ST_DT_ABGEL_MASK               0x00FF0000u
#define HNAP_SYNC_ST_LETZTE_LSB                  24u
#define HNAP_SYNC_ST_LETZTE_WIDTH                3u
#define HNAP_SYNC_ST_LETZTE_MASK                 0x07000000u

#define HNAP_REG_CNT_SYNC_FREI                0x15Cu   /* RO */
#define HNAP_CNT_SYNC_FREI_RESET              0x00000000u
#define HNAP_CNT_SYNC_FREI_CNT_LSB               0u
#define HNAP_CNT_SYNC_FREI_CNT_WIDTH             32u
#define HNAP_CNT_SYNC_FREI_CNT_MASK              0xFFFFFFFFu

#define HNAP_REG_CNT_SYNC_ABGEL               0x160u   /* RO */
#define HNAP_CNT_SYNC_ABGEL_RESET             0x00000000u
#define HNAP_CNT_SYNC_ABGEL_CNT_LSB              0u
#define HNAP_CNT_SYNC_ABGEL_CNT_WIDTH            32u
#define HNAP_CNT_SYNC_ABGEL_CNT_MASK             0xFFFFFFFFu

#define HNAP_REG_CNT_SYNC_VERLUST             0x164u   /* RO */
#define HNAP_CNT_SYNC_VERLUST_RESET           0x00000000u
#define HNAP_CNT_SYNC_VERLUST_CNT_LSB            0u
#define HNAP_CNT_SYNC_VERLUST_CNT_WIDTH          32u
#define HNAP_CNT_SYNC_VERLUST_CNT_MASK           0xFFFFFFFFu

#define HNAP_REG_CNT_SYNC_DET                 0x168u   /* RO */
#define HNAP_CNT_SYNC_DET_RESET               0x00000000u
#define HNAP_CNT_SYNC_DET_CNT_LSB                0u
#define HNAP_CNT_SYNC_DET_CNT_WIDTH              32u
#define HNAP_CNT_SYNC_DET_CNT_MASK               0xFFFFFFFFu

#define HNAP_REG_CNT_SYNC_S1FEHL              0x16Cu   /* RO */
#define HNAP_CNT_SYNC_S1FEHL_RESET            0x00000000u
#define HNAP_CNT_SYNC_S1FEHL_CNT_LSB             0u
#define HNAP_CNT_SYNC_S1FEHL_CNT_WIDTH           32u
#define HNAP_CNT_SYNC_S1FEHL_CNT_MASK            0xFFFFFFFFu

#define HNAP_REG_NG_TA                        0x170u   /* RW */
#define HNAP_NG_TA_RESET                      0x00000000u
#define HNAP_NG_TA_SOLL_LSB                      0u
#define HNAP_NG_TA_SOLL_WIDTH                    16u
#define HNAP_NG_TA_SOLL_MASK                     0x0000FFFFu
#define HNAP_NG_TA_IST_LSB                       16u
#define HNAP_NG_TA_IST_WIDTH                     16u
#define HNAP_NG_TA_IST_MASK                      0xFFFF0000u

#define HNAP_REG_NG_PEGEL                     0x174u   /* RW */
#define HNAP_NG_PEGEL_RESET                   0x00000000u
#define HNAP_NG_PEGEL_SOLL_LSB                   0u
#define HNAP_NG_PEGEL_SOLL_WIDTH                 7u
#define HNAP_NG_PEGEL_SOLL_MASK                  0x0000007Fu
#define HNAP_NG_PEGEL_IST_LSB                    16u
#define HNAP_NG_PEGEL_IST_WIDTH                  7u
#define HNAP_NG_PEGEL_IST_MASK                   0x007F0000u

#define HNAP_REG_NG_STELL_AB                  0x17Cu   /* RW */
#define HNAP_NG_STELL_AB_RESET                0x00000000u
#define HNAP_NG_STELL_AB_SF_LSB                  0u
#define HNAP_NG_STELL_AB_SF_WIDTH                3u
#define HNAP_NG_STELL_AB_SF_MASK                 0x00000007u
#define HNAP_NG_STELL_AB_FRAME_LSB               3u
#define HNAP_NG_STELL_AB_FRAME_WIDTH             16u
#define HNAP_NG_STELL_AB_FRAME_MASK              0x0007FFF8u
#define HNAP_NG_STELL_AB_WIRKSAM_LSB             30u
#define HNAP_NG_STELL_AB_WIRKSAM_WIDTH           1u
#define HNAP_NG_STELL_AB_WIRKSAM_MASK            0x40000000u
#define HNAP_NG_STELL_AB_SCHARF_LSB              31u
#define HNAP_NG_STELL_AB_SCHARF_WIDTH            1u
#define HNAP_NG_STELL_AB_SCHARF_MASK             0x80000000u

#define HNAP_REG_CNT_SW_TREFFER               0x180u   /* RO */
#define HNAP_CNT_SW_TREFFER_RESET             0x00000000u
#define HNAP_CNT_SW_TREFFER_CNT_LSB              0u
#define HNAP_CNT_SW_TREFFER_CNT_WIDTH            32u
#define HNAP_CNT_SW_TREFFER_CNT_MASK             0xFFFFFFFFu

#define HNAP_REG_CNT_SW_LEER                  0x184u   /* RO */
#define HNAP_CNT_SW_LEER_RESET                0x00000000u
#define HNAP_CNT_SW_LEER_CNT_LSB                 0u
#define HNAP_CNT_SW_LEER_CNT_WIDTH               32u
#define HNAP_CNT_SW_LEER_CNT_MASK                0xFFFFFFFFu

#define HNAP_REG_CNT_VERLOREN_FENSTER         0x188u   /* RO */
#define HNAP_CNT_VERLOREN_FENSTER_RESET       0x00000000u
#define HNAP_CNT_VERLOREN_FENSTER_CNT_LSB        0u
#define HNAP_CNT_VERLOREN_FENSTER_CNT_WIDTH      32u
#define HNAP_CNT_VERLOREN_FENSTER_CNT_MASK       0xFFFFFFFFu

#define HNAP_REG_CNT_VERLOREN_STAU            0x18Cu   /* RO */
#define HNAP_CNT_VERLOREN_STAU_RESET          0x00000000u
#define HNAP_CNT_VERLOREN_STAU_CNT_LSB           0u
#define HNAP_CNT_VERLOREN_STAU_CNT_WIDTH         32u
#define HNAP_CNT_VERLOREN_STAU_CNT_MASK          0xFFFFFFFFu

#define HNAP_REG_CNT_VERLOREN_AUFTRAG         0x190u   /* RO */
#define HNAP_CNT_VERLOREN_AUFTRAG_RESET       0x00000000u
#define HNAP_CNT_VERLOREN_AUFTRAG_CNT_LSB        0u
#define HNAP_CNT_VERLOREN_AUFTRAG_CNT_WIDTH      32u
#define HNAP_CNT_VERLOREN_AUFTRAG_CNT_MASK       0xFFFFFFFFu

#define HNAP_REG_CNT_VERLOREN_DEKODER         0x194u   /* RO */
#define HNAP_CNT_VERLOREN_DEKODER_RESET       0x00000000u
#define HNAP_CNT_VERLOREN_DEKODER_CNT_LSB        0u
#define HNAP_CNT_VERLOREN_DEKODER_CNT_WIDTH      32u
#define HNAP_CNT_VERLOREN_DEKODER_CNT_MASK       0xFFFFFFFFu

#define HNAP_REG_CNT_TON                      0x198u   /* RO */
#define HNAP_CNT_TON_RESET                    0x00000000u
#define HNAP_CNT_TON_CNT_LSB                     0u
#define HNAP_CNT_TON_CNT_WIDTH                   32u
#define HNAP_CNT_TON_CNT_MASK                    0xFFFFFFFFu

#define HNAP_REG_CNT_HARQ_KOMB                0x19Cu   /* RO */
#define HNAP_CNT_HARQ_KOMB_RESET              0x00000000u
#define HNAP_CNT_HARQ_KOMB_CNT_LSB               0u
#define HNAP_CNT_HARQ_KOMB_CNT_WIDTH             32u
#define HNAP_CNT_HARQ_KOMB_CNT_MASK              0xFFFFFFFFu

#define HNAP_REG_RX_DESC0_LO                  0x1A0u   /* RW */
#define HNAP_RX_DESC0_LO_RESET                0xF000F000u
#define HNAP_RX_DESC0_LO_NUTZER0_LSB             0u
#define HNAP_RX_DESC0_LO_NUTZER0_WIDTH           6u
#define HNAP_RX_DESC0_LO_NUTZER0_MASK            0x0000003Fu
#define HNAP_RX_DESC0_LO_PLATZ0_LSB              6u
#define HNAP_RX_DESC0_LO_PLATZ0_WIDTH            3u
#define HNAP_RX_DESC0_LO_PLATZ0_MASK             0x000001C0u
#define HNAP_RX_DESC0_LO_NEU0_LSB                9u
#define HNAP_RX_DESC0_LO_NEU0_WIDTH              1u
#define HNAP_RX_DESC0_LO_NEU0_MASK               0x00000200u
#define HNAP_RX_DESC0_LO_RV0_LSB                 10u
#define HNAP_RX_DESC0_LO_RV0_WIDTH               2u
#define HNAP_RX_DESC0_LO_RV0_MASK                0x00000C00u
#define HNAP_RX_DESC0_LO_STUFE0_LSB              12u
#define HNAP_RX_DESC0_LO_STUFE0_WIDTH            4u
#define HNAP_RX_DESC0_LO_STUFE0_MASK             0x0000F000u
#define HNAP_RX_DESC0_LO_NUTZER1_LSB             16u
#define HNAP_RX_DESC0_LO_NUTZER1_WIDTH           6u
#define HNAP_RX_DESC0_LO_NUTZER1_MASK            0x003F0000u
#define HNAP_RX_DESC0_LO_PLATZ1_LSB              22u
#define HNAP_RX_DESC0_LO_PLATZ1_WIDTH            3u
#define HNAP_RX_DESC0_LO_PLATZ1_MASK             0x01C00000u
#define HNAP_RX_DESC0_LO_NEU1_LSB                25u
#define HNAP_RX_DESC0_LO_NEU1_WIDTH              1u
#define HNAP_RX_DESC0_LO_NEU1_MASK               0x02000000u
#define HNAP_RX_DESC0_LO_RV1_LSB                 26u
#define HNAP_RX_DESC0_LO_RV1_WIDTH               2u
#define HNAP_RX_DESC0_LO_RV1_MASK                0x0C000000u
#define HNAP_RX_DESC0_LO_STUFE1_LSB              28u
#define HNAP_RX_DESC0_LO_STUFE1_WIDTH            4u
#define HNAP_RX_DESC0_LO_STUFE1_MASK             0xF0000000u

#define HNAP_REG_RX_DESC0_HI                  0x1A4u   /* RW */
#define HNAP_RX_DESC0_HI_RESET                0xF000F000u
#define HNAP_RX_DESC0_HI_NUTZER2_LSB             0u
#define HNAP_RX_DESC0_HI_NUTZER2_WIDTH           6u
#define HNAP_RX_DESC0_HI_NUTZER2_MASK            0x0000003Fu
#define HNAP_RX_DESC0_HI_PLATZ2_LSB              6u
#define HNAP_RX_DESC0_HI_PLATZ2_WIDTH            3u
#define HNAP_RX_DESC0_HI_PLATZ2_MASK             0x000001C0u
#define HNAP_RX_DESC0_HI_NEU2_LSB                9u
#define HNAP_RX_DESC0_HI_NEU2_WIDTH              1u
#define HNAP_RX_DESC0_HI_NEU2_MASK               0x00000200u
#define HNAP_RX_DESC0_HI_RV2_LSB                 10u
#define HNAP_RX_DESC0_HI_RV2_WIDTH               2u
#define HNAP_RX_DESC0_HI_RV2_MASK                0x00000C00u
#define HNAP_RX_DESC0_HI_STUFE2_LSB              12u
#define HNAP_RX_DESC0_HI_STUFE2_WIDTH            4u
#define HNAP_RX_DESC0_HI_STUFE2_MASK             0x0000F000u
#define HNAP_RX_DESC0_HI_NUTZER3_LSB             16u
#define HNAP_RX_DESC0_HI_NUTZER3_WIDTH           6u
#define HNAP_RX_DESC0_HI_NUTZER3_MASK            0x003F0000u
#define HNAP_RX_DESC0_HI_PLATZ3_LSB              22u
#define HNAP_RX_DESC0_HI_PLATZ3_WIDTH            3u
#define HNAP_RX_DESC0_HI_PLATZ3_MASK             0x01C00000u
#define HNAP_RX_DESC0_HI_NEU3_LSB                25u
#define HNAP_RX_DESC0_HI_NEU3_WIDTH              1u
#define HNAP_RX_DESC0_HI_NEU3_MASK               0x02000000u
#define HNAP_RX_DESC0_HI_RV3_LSB                 26u
#define HNAP_RX_DESC0_HI_RV3_WIDTH               2u
#define HNAP_RX_DESC0_HI_RV3_MASK                0x0C000000u
#define HNAP_RX_DESC0_HI_STUFE3_LSB              28u
#define HNAP_RX_DESC0_HI_STUFE3_WIDTH            4u
#define HNAP_RX_DESC0_HI_STUFE3_MASK             0xF0000000u

#define HNAP_REG_RX_DESC1_LO                  0x1A8u   /* RW */
#define HNAP_RX_DESC1_LO_RESET                0xF000F000u
#define HNAP_RX_DESC1_LO_NUTZER0_LSB             0u
#define HNAP_RX_DESC1_LO_NUTZER0_WIDTH           6u
#define HNAP_RX_DESC1_LO_NUTZER0_MASK            0x0000003Fu
#define HNAP_RX_DESC1_LO_PLATZ0_LSB              6u
#define HNAP_RX_DESC1_LO_PLATZ0_WIDTH            3u
#define HNAP_RX_DESC1_LO_PLATZ0_MASK             0x000001C0u
#define HNAP_RX_DESC1_LO_NEU0_LSB                9u
#define HNAP_RX_DESC1_LO_NEU0_WIDTH              1u
#define HNAP_RX_DESC1_LO_NEU0_MASK               0x00000200u
#define HNAP_RX_DESC1_LO_RV0_LSB                 10u
#define HNAP_RX_DESC1_LO_RV0_WIDTH               2u
#define HNAP_RX_DESC1_LO_RV0_MASK                0x00000C00u
#define HNAP_RX_DESC1_LO_STUFE0_LSB              12u
#define HNAP_RX_DESC1_LO_STUFE0_WIDTH            4u
#define HNAP_RX_DESC1_LO_STUFE0_MASK             0x0000F000u
#define HNAP_RX_DESC1_LO_NUTZER1_LSB             16u
#define HNAP_RX_DESC1_LO_NUTZER1_WIDTH           6u
#define HNAP_RX_DESC1_LO_NUTZER1_MASK            0x003F0000u
#define HNAP_RX_DESC1_LO_PLATZ1_LSB              22u
#define HNAP_RX_DESC1_LO_PLATZ1_WIDTH            3u
#define HNAP_RX_DESC1_LO_PLATZ1_MASK             0x01C00000u
#define HNAP_RX_DESC1_LO_NEU1_LSB                25u
#define HNAP_RX_DESC1_LO_NEU1_WIDTH              1u
#define HNAP_RX_DESC1_LO_NEU1_MASK               0x02000000u
#define HNAP_RX_DESC1_LO_RV1_LSB                 26u
#define HNAP_RX_DESC1_LO_RV1_WIDTH               2u
#define HNAP_RX_DESC1_LO_RV1_MASK                0x0C000000u
#define HNAP_RX_DESC1_LO_STUFE1_LSB              28u
#define HNAP_RX_DESC1_LO_STUFE1_WIDTH            4u
#define HNAP_RX_DESC1_LO_STUFE1_MASK             0xF0000000u

#define HNAP_REG_RX_DESC1_HI                  0x1ACu   /* RW */
#define HNAP_RX_DESC1_HI_RESET                0xF000F000u
#define HNAP_RX_DESC1_HI_NUTZER2_LSB             0u
#define HNAP_RX_DESC1_HI_NUTZER2_WIDTH           6u
#define HNAP_RX_DESC1_HI_NUTZER2_MASK            0x0000003Fu
#define HNAP_RX_DESC1_HI_PLATZ2_LSB              6u
#define HNAP_RX_DESC1_HI_PLATZ2_WIDTH            3u
#define HNAP_RX_DESC1_HI_PLATZ2_MASK             0x000001C0u
#define HNAP_RX_DESC1_HI_NEU2_LSB                9u
#define HNAP_RX_DESC1_HI_NEU2_WIDTH              1u
#define HNAP_RX_DESC1_HI_NEU2_MASK               0x00000200u
#define HNAP_RX_DESC1_HI_RV2_LSB                 10u
#define HNAP_RX_DESC1_HI_RV2_WIDTH               2u
#define HNAP_RX_DESC1_HI_RV2_MASK                0x00000C00u
#define HNAP_RX_DESC1_HI_STUFE2_LSB              12u
#define HNAP_RX_DESC1_HI_STUFE2_WIDTH            4u
#define HNAP_RX_DESC1_HI_STUFE2_MASK             0x0000F000u
#define HNAP_RX_DESC1_HI_NUTZER3_LSB             16u
#define HNAP_RX_DESC1_HI_NUTZER3_WIDTH           6u
#define HNAP_RX_DESC1_HI_NUTZER3_MASK            0x003F0000u
#define HNAP_RX_DESC1_HI_PLATZ3_LSB              22u
#define HNAP_RX_DESC1_HI_PLATZ3_WIDTH            3u
#define HNAP_RX_DESC1_HI_PLATZ3_MASK             0x01C00000u
#define HNAP_RX_DESC1_HI_NEU3_LSB                25u
#define HNAP_RX_DESC1_HI_NEU3_WIDTH              1u
#define HNAP_RX_DESC1_HI_NEU3_MASK               0x02000000u
#define HNAP_RX_DESC1_HI_RV3_LSB                 26u
#define HNAP_RX_DESC1_HI_RV3_WIDTH               2u
#define HNAP_RX_DESC1_HI_RV3_MASK                0x0C000000u
#define HNAP_RX_DESC1_HI_STUFE3_LSB              28u
#define HNAP_RX_DESC1_HI_STUFE3_WIDTH            4u
#define HNAP_RX_DESC1_HI_STUFE3_MASK             0xF0000000u

#define HNAP_REG_SW_TAB0                      0x1B0u   /* RW */
#define HNAP_SW_TAB0_RESET                    0x00000000u
#define HNAP_SW_TAB0_KAND0_LSB                   0u
#define HNAP_SW_TAB0_KAND0_WIDTH                 3u
#define HNAP_SW_TAB0_KAND0_MASK                  0x00000007u
#define HNAP_SW_TAB0_VALID0_LSB                  3u
#define HNAP_SW_TAB0_VALID0_WIDTH                1u
#define HNAP_SW_TAB0_VALID0_MASK                 0x00000008u
#define HNAP_SW_TAB0_KAND1_LSB                   4u
#define HNAP_SW_TAB0_KAND1_WIDTH                 3u
#define HNAP_SW_TAB0_KAND1_MASK                  0x00000070u
#define HNAP_SW_TAB0_VALID1_LSB                  7u
#define HNAP_SW_TAB0_VALID1_WIDTH                1u
#define HNAP_SW_TAB0_VALID1_MASK                 0x00000080u
#define HNAP_SW_TAB0_KAND2_LSB                   8u
#define HNAP_SW_TAB0_KAND2_WIDTH                 3u
#define HNAP_SW_TAB0_KAND2_MASK                  0x00000700u
#define HNAP_SW_TAB0_VALID2_LSB                  11u
#define HNAP_SW_TAB0_VALID2_WIDTH                1u
#define HNAP_SW_TAB0_VALID2_MASK                 0x00000800u
#define HNAP_SW_TAB0_SB_VALID_LSB                12u
#define HNAP_SW_TAB0_SB_VALID_WIDTH              1u
#define HNAP_SW_TAB0_SB_VALID_MASK               0x00001000u
#define HNAP_SW_TAB0_RING_L_LSB                  16u
#define HNAP_SW_TAB0_RING_L_WIDTH                7u
#define HNAP_SW_TAB0_RING_L_MASK                 0x007F0000u
#define HNAP_SW_TAB0_SB_L_LSB                    24u
#define HNAP_SW_TAB0_SB_L_WIDTH                  8u
#define HNAP_SW_TAB0_SB_L_MASK                   0xFF000000u

#define HNAP_REG_SW_TAB1                      0x1B4u   /* RW */
#define HNAP_SW_TAB1_RESET                    0x00000000u
#define HNAP_SW_TAB1_KAND0_LSB                   0u
#define HNAP_SW_TAB1_KAND0_WIDTH                 3u
#define HNAP_SW_TAB1_KAND0_MASK                  0x00000007u
#define HNAP_SW_TAB1_VALID0_LSB                  3u
#define HNAP_SW_TAB1_VALID0_WIDTH                1u
#define HNAP_SW_TAB1_VALID0_MASK                 0x00000008u
#define HNAP_SW_TAB1_KAND1_LSB                   4u
#define HNAP_SW_TAB1_KAND1_WIDTH                 3u
#define HNAP_SW_TAB1_KAND1_MASK                  0x00000070u
#define HNAP_SW_TAB1_VALID1_LSB                  7u
#define HNAP_SW_TAB1_VALID1_WIDTH                1u
#define HNAP_SW_TAB1_VALID1_MASK                 0x00000080u
#define HNAP_SW_TAB1_KAND2_LSB                   8u
#define HNAP_SW_TAB1_KAND2_WIDTH                 3u
#define HNAP_SW_TAB1_KAND2_MASK                  0x00000700u
#define HNAP_SW_TAB1_VALID2_LSB                  11u
#define HNAP_SW_TAB1_VALID2_WIDTH                1u
#define HNAP_SW_TAB1_VALID2_MASK                 0x00000800u
#define HNAP_SW_TAB1_SB_VALID_LSB                12u
#define HNAP_SW_TAB1_SB_VALID_WIDTH              1u
#define HNAP_SW_TAB1_SB_VALID_MASK               0x00001000u
#define HNAP_SW_TAB1_RING_L_LSB                  16u
#define HNAP_SW_TAB1_RING_L_WIDTH                7u
#define HNAP_SW_TAB1_RING_L_MASK                 0x007F0000u
#define HNAP_SW_TAB1_SB_L_LSB                    24u
#define HNAP_SW_TAB1_SB_L_WIDTH                  8u
#define HNAP_SW_TAB1_SB_L_MASK                   0xFF000000u

#define HNAP_REG_NG_MITTEL_LO                 0x1B8u   /* RW */
#define HNAP_NG_MITTEL_LO_RESET               0x00000000u
#define HNAP_NG_MITTEL_LO_MITTEL_LSB             0u
#define HNAP_NG_MITTEL_LO_MITTEL_WIDTH           32u
#define HNAP_NG_MITTEL_LO_MITTEL_MASK            0xFFFFFFFFu

#define HNAP_REG_NG_MITTEL_HI                 0x1BCu   /* RW */
#define HNAP_NG_MITTEL_HI_RESET               0x00000000u
#define HNAP_NG_MITTEL_HI_MITTEL_LSB             0u
#define HNAP_NG_MITTEL_HI_MITTEL_WIDTH           32u
#define HNAP_NG_MITTEL_HI_MITTEL_MASK            0xFFFFFFFFu

#define HNAP_REG_RX_SOND                      0x1C0u   /* RW */
#define HNAP_RX_SOND_RESET                    0x00000000u
#define HNAP_RX_SOND_NUTZER0_LSB                 0u
#define HNAP_RX_SOND_NUTZER0_WIDTH               6u
#define HNAP_RX_SOND_NUTZER0_MASK                0x0000003Fu
#define HNAP_RX_SOND_VALID0_LSB                  7u
#define HNAP_RX_SOND_VALID0_WIDTH                1u
#define HNAP_RX_SOND_VALID0_MASK                 0x00000080u
#define HNAP_RX_SOND_NUTZER1_LSB                 8u
#define HNAP_RX_SOND_NUTZER1_WIDTH               6u
#define HNAP_RX_SOND_NUTZER1_MASK                0x00003F00u
#define HNAP_RX_SOND_VALID1_LSB                  15u
#define HNAP_RX_SOND_VALID1_WIDTH                1u
#define HNAP_RX_SOND_VALID1_MASK                 0x00008000u

#define HNAP_REG_UE_TON                       0x1E0u   /* RW */
#define HNAP_UE_TON_RESET                     0x00000000u
#define HNAP_UE_TON_SR_LSB                       0u
#define HNAP_UE_TON_SR_WIDTH                     1u
#define HNAP_UE_TON_SR_MASK                      0x00000001u
#define HNAP_UE_TON_SOND_LSB                     2u
#define HNAP_UE_TON_SOND_WIDTH                   1u
#define HNAP_UE_TON_SOND_MASK                    0x00000004u
#define HNAP_UE_TON_SR_T1_LSB                    1u
#define HNAP_UE_TON_SR_T1_WIDTH                  1u
#define HNAP_UE_TON_SR_T1_MASK                   0x00000002u
#define HNAP_UE_TON_QART_LSB                     4u
#define HNAP_UE_TON_QART_WIDTH                   2u
#define HNAP_UE_TON_QART_MASK                    0x00000030u
#define HNAP_UE_TON_SRTON_LSB                    8u
#define HNAP_UE_TON_SRTON_WIDTH                  6u
#define HNAP_UE_TON_SRTON_MASK                   0x00003F00u
#define HNAP_UE_TON_T2_Q_LSB                     16u
#define HNAP_UE_TON_T2_Q_WIDTH                   8u
#define HNAP_UE_TON_T2_Q_MASK                    0x00FF0000u
#define HNAP_UE_TON_T2_SR_LSB                    24u
#define HNAP_UE_TON_T2_SR_WIDTH                  1u
#define HNAP_UE_TON_T2_SR_MASK                   0x01000000u
#define HNAP_UE_TON_T1_Q_LSB                     25u
#define HNAP_UE_TON_T1_Q_WIDTH                   4u
#define HNAP_UE_TON_T1_Q_MASK                    0x1E000000u
#define HNAP_UE_TON_T1_SR_LSB                    29u
#define HNAP_UE_TON_T1_SR_WIDTH                  1u
#define HNAP_UE_TON_T1_SR_MASK                   0x20000000u
#define HNAP_UE_TON_SOND_ST_LSB                  30u
#define HNAP_UE_TON_SOND_ST_WIDTH                1u
#define HNAP_UE_TON_SOND_ST_MASK                 0x40000000u

#define HNAP_REG_NG_UE_ID                     0x1E4u   /* RW */
#define HNAP_NG_UE_ID_RESET                   0x00000000u
#define HNAP_NG_UE_ID_EK_LSB                     0u
#define HNAP_NG_UE_ID_EK_WIDTH                   16u
#define HNAP_NG_UE_ID_EK_MASK                    0x0000FFFFu
#define HNAP_NG_UE_ID_ASSOCIATED_LSB             16u
#define HNAP_NG_UE_ID_ASSOCIATED_WIDTH           1u
#define HNAP_NG_UE_ID_ASSOCIATED_MASK            0x00010000u
#define HNAP_NG_UE_ID_BC_LSB                     17u
#define HNAP_NG_UE_ID_BC_WIDTH                   1u
#define HNAP_NG_UE_ID_BC_MASK                    0x00020000u
#define HNAP_NG_UE_ID_SB_LESEN_LSB               18u
#define HNAP_NG_UE_ID_SB_LESEN_WIDTH             1u
#define HNAP_NG_UE_ID_SB_LESEN_MASK              0x00040000u
#define HNAP_NG_UE_ID_GRUPPE_LSB                 20u
#define HNAP_NG_UE_ID_GRUPPE_WIDTH               4u
#define HNAP_NG_UE_ID_GRUPPE_MASK                0x00F00000u
#define HNAP_NG_UE_ID_G_GILT_LSB                 24u
#define HNAP_NG_UE_ID_G_GILT_WIDTH               1u
#define HNAP_NG_UE_ID_G_GILT_MASK                0x01000000u

#define HNAP_REG_NG_KTX                       0x1E8u   /* RW */
#define HNAP_NG_KTX_RESET                     0x00000000u
#define HNAP_NG_KTX_DTHETA_LSB                   0u
#define HNAP_NG_KTX_DTHETA_WIDTH                 32u
#define HNAP_NG_KTX_DTHETA_MASK                  0xFFFFFFFFu

#define HNAP_REG_NG_KTX_ST                    0x1ECu   /* RW */
#define HNAP_NG_KTX_ST_RESET                  0x00000000u
#define HNAP_NG_KTX_ST_N_LSB                     0u
#define HNAP_NG_KTX_ST_N_WIDTH                   4u
#define HNAP_NG_KTX_ST_N_MASK                    0x0000000Fu
#define HNAP_NG_KTX_ST_M_LSB                     4u
#define HNAP_NG_KTX_ST_M_WIDTH                   4u
#define HNAP_NG_KTX_ST_M_MASK                    0x000000F0u
#define HNAP_NG_KTX_ST_CLR_LSB                   8u
#define HNAP_NG_KTX_ST_CLR_WIDTH                 1u
#define HNAP_NG_KTX_ST_CLR_MASK                  0x00000100u
#define HNAP_NG_KTX_ST_HG_NEU_LSB                9u
#define HNAP_NG_KTX_ST_HG_NEU_WIDTH              1u
#define HNAP_NG_KTX_ST_HG_NEU_MASK               0x00000200u
#define HNAP_NG_KTX_ST_ALLE_LSB                  10u
#define HNAP_NG_KTX_ST_ALLE_WIDTH                1u
#define HNAP_NG_KTX_ST_ALLE_MASK                 0x00000400u
#define HNAP_NG_KTX_ST_IDX_LSB                   16u
#define HNAP_NG_KTX_ST_IDX_WIDTH                 6u
#define HNAP_NG_KTX_ST_IDX_MASK                  0x003F0000u
#define HNAP_NG_KTX_ST_IDX_AKT_LSB               22u
#define HNAP_NG_KTX_ST_IDX_AKT_WIDTH             6u
#define HNAP_NG_KTX_ST_IDX_AKT_MASK              0x0FC00000u

#define HNAP_REG_NG_TON                       0x1F0u   /* RW */
#define HNAP_NG_TON_RESET                     0x003C2480u
#define HNAP_NG_TON_C16_LSB                      0u
#define HNAP_NG_TON_C16_WIDTH                    8u
#define HNAP_NG_TON_C16_MASK                     0x000000FFu
#define HNAP_NG_TON_XN_LSB                       8u
#define HNAP_NG_TON_XN_WIDTH                     8u
#define HNAP_NG_TON_XN_MASK                      0x0000FF00u
#define HNAP_NG_TON_XM_LSB                       16u
#define HNAP_NG_TON_XM_WIDTH                     8u
#define HNAP_NG_TON_XM_MASK                      0x00FF0000u

#define HNAP_REG_NG_HARQ                      0x1F4u   /* RW */
#define HNAP_NG_HARQ_RESET                    0x00000000u
#define HNAP_NG_HARQ_NDI_LSB                     0u
#define HNAP_NG_HARQ_NDI_WIDTH                   8u
#define HNAP_NG_HARQ_NDI_MASK                    0x000000FFu
#define HNAP_NG_HARQ_BEKANNT_LSB                 8u
#define HNAP_NG_HARQ_BEKANNT_WIDTH               8u
#define HNAP_NG_HARQ_BEKANNT_MASK                0x0000FF00u
#define HNAP_NG_HARQ_GILT_LSB                    16u
#define HNAP_NG_HARQ_GILT_WIDTH                  8u
#define HNAP_NG_HARQ_GILT_MASK                   0x00FF0000u
#define HNAP_NG_HARQ_CLR_LSB                     31u
#define HNAP_NG_HARQ_CLR_WIDTH                   1u
#define HNAP_NG_HARQ_CLR_MASK                    0x80000000u

/* ---- RXQ-Paketformat (ARCH §8.3) ---- */
#define HNAP_RXQ_DEPTH_WORDS      4096u
#define HNAP_RXQ_MAGIC            0xA5u
#define HNAP_RXQ_HEADER_WORDS     4u
#define HNAP_RXQ_PAYLOAD_WORDS(len) (((uint32_t)(len) + 3u) >> 2)
#define HNAP_RXQ_PAYLOAD_BYTE(words, i) \
    ((uint8_t)((words)[HNAP_RXQ_HEADER_WORDS + ((i) >> 2)] >> (8u * ((i) & 3u))))
#define HNAP_RXQ_W0_MAGIC_LSB                    24u
#define HNAP_RXQ_W0_MAGIC_WIDTH                  8u
#define HNAP_RXQ_W0_MAGIC_MASK                   0xFF000000u
#define HNAP_RXQ_W0_TYPE_LSB                     20u
#define HNAP_RXQ_W0_TYPE_WIDTH                   4u
#define HNAP_RXQ_W0_TYPE_MASK                    0x00F00000u
#define HNAP_RXQ_W0_USERID_LSB                   16u
#define HNAP_RXQ_W0_USERID_WIDTH                 4u
#define HNAP_RXQ_W0_USERID_MASK                  0x000F0000u
#define HNAP_RXQ_W0_MCS_LSB                      13u
#define HNAP_RXQ_W0_MCS_WIDTH                    3u
#define HNAP_RXQ_W0_MCS_MASK                     0x0000E000u
#define HNAP_RXQ_W0_CRC_OK_LSB                   12u
#define HNAP_RXQ_W0_CRC_OK_WIDTH                 1u
#define HNAP_RXQ_W0_CRC_OK_MASK                  0x00001000u
#define HNAP_RXQ_W0_LEN_LSB                      0u
#define HNAP_RXQ_W0_LEN_WIDTH                    12u
#define HNAP_RXQ_W0_LEN_MASK                     0x00000FFFu
#define HNAP_RXQ_W1_FRAME_LSB                    16u
#define HNAP_RXQ_W1_FRAME_WIDTH                  16u
#define HNAP_RXQ_W1_FRAME_MASK                   0xFFFF0000u
#define HNAP_RXQ_W1_SF_LSB                       13u
#define HNAP_RXQ_W1_SF_WIDTH                     3u
#define HNAP_RXQ_W1_SF_MASK                      0x0000E000u
#define HNAP_RXQ_W1_SLOT_LSB                     11u
#define HNAP_RXQ_W1_SLOT_WIDTH                   2u
#define HNAP_RXQ_W1_SLOT_MASK                    0x00001800u
#define HNAP_RXQ_W1_KIND_LSB                     8u
#define HNAP_RXQ_W1_KIND_WIDTH                   3u
#define HNAP_RXQ_W1_KIND_MASK                    0x00000700u
#define HNAP_RXQ_W1_PARITY_LSB                   7u
#define HNAP_RXQ_W1_PARITY_WIDTH                 1u
#define HNAP_RXQ_W1_PARITY_MASK                  0x00000080u
#define HNAP_RXQ_W1_FLAGS_LSB                    0u
#define HNAP_RXQ_W1_FLAGS_WIDTH                  7u
#define HNAP_RXQ_W1_FLAGS_MASK                   0x0000007Fu
#define HNAP_RXQ_W2_CFO_LSB                      0u
#define HNAP_RXQ_W2_CFO_WIDTH                    32u
#define HNAP_RXQ_W2_CFO_MASK                     0xFFFFFFFFu
#define HNAP_RXQ_W3_TIMING_LSB                   16u
#define HNAP_RXQ_W3_TIMING_WIDTH                 16u
#define HNAP_RXQ_W3_TIMING_MASK                  0xFFFF0000u
#define HNAP_RXQ_W3_RSSI_E_HI_LSB                0u
#define HNAP_RXQ_W3_RSSI_E_HI_WIDTH              16u
#define HNAP_RXQ_W3_RSSI_E_HI_MASK               0x0000FFFFu
#define HNAP_RXQ_TYPE_DL_UNICAST       0u
#define HNAP_RXQ_TYPE_DL_BROADCAST     1u
#define HNAP_RXQ_TYPE_SYNCINFO         2u
#define HNAP_RXQ_TYPE_DLCTRL           3u
#define HNAP_RXQ_TYPE_UL_DATA          4u
#define HNAP_RXQ_TYPE_ULCTRL           5u
#define HNAP_RXQ_TYPE_ASSOC_REQ        6u
#define HNAP_RXQ_TYPE_SYNC_EVENT       7u
#define HNAP_RXQ_TYPE_TON              8u
#define HNAP_RXQ_TYPE_SOND             9u
#define HNAP_RXQ_TYPE_SW               10u
#define HNAP_RXQ_TYPE_SB               11u
#define HNAP_RXQ_TYPE_RA               12u
#define HNAP_RXQ_TYPE_TRACE            14u
#define HNAP_RXQ_TYPE_OVERFLOW         15u
#define HNAP_RXQ_KIND_BYTES            0u
#define HNAP_RXQ_KIND_SOFTBITS         1u
#define HNAP_RXQ_KIND_CELLS            2u
#define HNAP_RXQ_KIND_SYNC_METRICS     3u
#define HNAP_RXQ_KIND_PILOT_FIT        4u
/* Ueberlaufmarke: W0 = 0xA5F00000 (type 15, len 0), W1 = 0, W2 = W0 des ersten verworfenen
 * Pakets, W3 = Zahl der bis dahin verworfenen Pakete */

/* ---- RXQ-Paketformat der NG-Datenpakete (ARCH §8.3), Nutzdaten ab Wort HNAP_RXQ_NG_HEADER_WORDS ---- */
#define HNAP_RXQ_NG_MAGIC         0xA6u
#define HNAP_RXQ_NG_HEADER_WORDS  5u
#define HNAP_RXQ_NG_W0_MAGIC_LSB                 24u
#define HNAP_RXQ_NG_W0_MAGIC_WIDTH               8u
#define HNAP_RXQ_NG_W0_MAGIC_MASK                0xFF000000u
#define HNAP_RXQ_NG_W0_TYPE_LSB                  20u
#define HNAP_RXQ_NG_W0_TYPE_WIDTH                4u
#define HNAP_RXQ_NG_W0_TYPE_MASK                 0x00F00000u
#define HNAP_RXQ_NG_W0_USERID_LSB                16u
#define HNAP_RXQ_NG_W0_USERID_WIDTH              4u
#define HNAP_RXQ_NG_W0_USERID_MASK               0x000F0000u
#define HNAP_RXQ_NG_W0_STUFE_LSB                 12u
#define HNAP_RXQ_NG_W0_STUFE_WIDTH               4u
#define HNAP_RXQ_NG_W0_STUFE_MASK                0x0000F000u
#define HNAP_RXQ_NG_W0_LEN_LSB                   0u
#define HNAP_RXQ_NG_W0_LEN_WIDTH                 12u
#define HNAP_RXQ_NG_W0_LEN_MASK                  0x00000FFFu
#define HNAP_RXQ_NG_W1_FRAME_LSB                 16u
#define HNAP_RXQ_NG_W1_FRAME_WIDTH               16u
#define HNAP_RXQ_NG_W1_FRAME_MASK                0xFFFF0000u
#define HNAP_RXQ_NG_W1_SF_LSB                    13u
#define HNAP_RXQ_NG_W1_SF_WIDTH                  3u
#define HNAP_RXQ_NG_W1_SF_MASK                   0x0000E000u
#define HNAP_RXQ_NG_W1_SLOT_LSB                  11u
#define HNAP_RXQ_NG_W1_SLOT_WIDTH                2u
#define HNAP_RXQ_NG_W1_SLOT_MASK                 0x00001800u
#define HNAP_RXQ_NG_W1_RV_LSB                    9u
#define HNAP_RXQ_NG_W1_RV_WIDTH                  2u
#define HNAP_RXQ_NG_W1_RV_MASK                   0x00000600u
#define HNAP_RXQ_NG_W1_CRC_OK_LSB                8u
#define HNAP_RXQ_NG_W1_CRC_OK_WIDTH              1u
#define HNAP_RXQ_NG_W1_CRC_OK_MASK               0x00000100u
#define HNAP_RXQ_NG_W1_PARITY_LSB                7u
#define HNAP_RXQ_NG_W1_PARITY_WIDTH              1u
#define HNAP_RXQ_NG_W1_PARITY_MASK               0x00000080u
#define HNAP_RXQ_NG_W1_SYN_OK_LSB                6u
#define HNAP_RXQ_NG_W1_SYN_OK_WIDTH              1u
#define HNAP_RXQ_NG_W1_SYN_OK_MASK               0x00000040u
#define HNAP_RXQ_NG_W1_DURCHLAEUFE_LSB           0u
#define HNAP_RXQ_NG_W1_DURCHLAEUFE_WIDTH         6u
#define HNAP_RXQ_NG_W1_DURCHLAEUFE_MASK          0x0000003Fu
#define HNAP_RXQ_NG_W2_CFO_LSB                   0u
#define HNAP_RXQ_NG_W2_CFO_WIDTH                 32u
#define HNAP_RXQ_NG_W2_CFO_MASK                  0xFFFFFFFFu
#define HNAP_RXQ_NG_W3_TAU_LSB                   16u
#define HNAP_RXQ_NG_W3_TAU_WIDTH                 16u
#define HNAP_RXQ_NG_W3_TAU_MASK                  0xFFFF0000u
#define HNAP_RXQ_NG_W3_RSSI_E_HI_LSB             0u
#define HNAP_RXQ_NG_W3_RSSI_E_HI_WIDTH           16u
#define HNAP_RXQ_NG_W3_RSSI_E_HI_MASK            0x0000FFFFu
#define HNAP_RXQ_NG_W4_SUM_YG_LSB                16u
#define HNAP_RXQ_NG_W4_SUM_YG_WIDTH              16u
#define HNAP_RXQ_NG_W4_SUM_YG_MASK               0xFFFF0000u
#define HNAP_RXQ_NG_W4_SUM_YU_LSB                0u
#define HNAP_RXQ_NG_W4_SUM_YU_WIDTH              16u
#define HNAP_RXQ_NG_W4_SUM_YU_MASK               0x0000FFFFu
#define HNAP_RXQ_NG_W5_KENNUNG_LSB               16u
#define HNAP_RXQ_NG_W5_KENNUNG_WIDTH             16u
#define HNAP_RXQ_NG_W5_KENNUNG_MASK              0xFFFF0000u
#define HNAP_RXQ_NG_W5_PROZESS_LSB               13u
#define HNAP_RXQ_NG_W5_PROZESS_WIDTH             3u
#define HNAP_RXQ_NG_W5_PROZESS_MASK              0x0000E000u
#define HNAP_RXQ_NG_W5_NEU_LSB                   12u
#define HNAP_RXQ_NG_W5_NEU_WIDTH                 1u
#define HNAP_RXQ_NG_W5_NEU_MASK                  0x00001000u
#define HNAP_RXQ_NG_W5_SENDUNGEN_LSB             10u
#define HNAP_RXQ_NG_W5_SENDUNGEN_WIDTH           2u
#define HNAP_RXQ_NG_W5_SENDUNGEN_MASK            0x00000C00u
#define HNAP_RXQ_NG_W5_PLATZ_LSB                 7u
#define HNAP_RXQ_NG_W5_PLATZ_WIDTH               3u
#define HNAP_RXQ_NG_W5_PLATZ_MASK                0x00000380u
#define HNAP_RXQ_NG_W5_VERLOREN_LSB              4u
#define HNAP_RXQ_NG_W5_VERLOREN_WIDTH            3u
#define HNAP_RXQ_NG_W5_VERLOREN_MASK             0x00000070u
#define HNAP_RXQ_NG_W5_MASKE_LSB                 0u
#define HNAP_RXQ_NG_W5_MASKE_WIDTH               3u
#define HNAP_RXQ_NG_W5_MASKE_MASK                0x00000007u

/* ---- RXQ-Paketformat der Stufe C (ARCH §8.3): Kopf 0xA7 mit W5, Nutzdaten ab Wort HNAP_RXQ_C_HEADER_WORDS ---- */
#define HNAP_RXQ_C_MAGIC          0xA7u
#define HNAP_RXQ_C_HEADER_WORDS   6u
#define HNAP_RXQ_C_W0_MAGIC_LSB                  24u
#define HNAP_RXQ_C_W0_MAGIC_WIDTH                8u
#define HNAP_RXQ_C_W0_MAGIC_MASK                 0xFF000000u
#define HNAP_RXQ_C_W0_TYPE_LSB                   20u
#define HNAP_RXQ_C_W0_TYPE_WIDTH                 4u
#define HNAP_RXQ_C_W0_TYPE_MASK                  0x00F00000u
#define HNAP_RXQ_C_W0_USERID_LSB                 16u
#define HNAP_RXQ_C_W0_USERID_WIDTH               4u
#define HNAP_RXQ_C_W0_USERID_MASK                0x000F0000u
#define HNAP_RXQ_C_W0_STUFE_LSB                  12u
#define HNAP_RXQ_C_W0_STUFE_WIDTH                4u
#define HNAP_RXQ_C_W0_STUFE_MASK                 0x0000F000u
#define HNAP_RXQ_C_W0_LEN_LSB                    0u
#define HNAP_RXQ_C_W0_LEN_WIDTH                  12u
#define HNAP_RXQ_C_W0_LEN_MASK                   0x00000FFFu
#define HNAP_RXQ_C_W1_FRAME_LSB                  16u
#define HNAP_RXQ_C_W1_FRAME_WIDTH                16u
#define HNAP_RXQ_C_W1_FRAME_MASK                 0xFFFF0000u
#define HNAP_RXQ_C_W1_SF_LSB                     13u
#define HNAP_RXQ_C_W1_SF_WIDTH                   3u
#define HNAP_RXQ_C_W1_SF_MASK                    0x0000E000u
#define HNAP_RXQ_C_W1_SLOT_LSB                   11u
#define HNAP_RXQ_C_W1_SLOT_WIDTH                 2u
#define HNAP_RXQ_C_W1_SLOT_MASK                  0x00001800u
#define HNAP_RXQ_C_W1_RV_LSB                     9u
#define HNAP_RXQ_C_W1_RV_WIDTH                   2u
#define HNAP_RXQ_C_W1_RV_MASK                    0x00000600u
#define HNAP_RXQ_C_W1_CRC_OK_LSB                 8u
#define HNAP_RXQ_C_W1_CRC_OK_WIDTH               1u
#define HNAP_RXQ_C_W1_CRC_OK_MASK                0x00000100u
#define HNAP_RXQ_C_W1_PARITY_LSB                 7u
#define HNAP_RXQ_C_W1_PARITY_WIDTH               1u
#define HNAP_RXQ_C_W1_PARITY_MASK                0x00000080u
#define HNAP_RXQ_C_W1_SYN_OK_LSB                 6u
#define HNAP_RXQ_C_W1_SYN_OK_WIDTH               1u
#define HNAP_RXQ_C_W1_SYN_OK_MASK                0x00000040u
#define HNAP_RXQ_C_W1_DURCHLAEUFE_LSB            0u
#define HNAP_RXQ_C_W1_DURCHLAEUFE_WIDTH          6u
#define HNAP_RXQ_C_W1_DURCHLAEUFE_MASK           0x0000003Fu
#define HNAP_RXQ_C_W2_CFO_LSB                    0u
#define HNAP_RXQ_C_W2_CFO_WIDTH                  32u
#define HNAP_RXQ_C_W2_CFO_MASK                   0xFFFFFFFFu
#define HNAP_RXQ_C_W3_TAU_LSB                    16u
#define HNAP_RXQ_C_W3_TAU_WIDTH                  16u
#define HNAP_RXQ_C_W3_TAU_MASK                   0xFFFF0000u
#define HNAP_RXQ_C_W3_RSSI_E_HI_LSB              0u
#define HNAP_RXQ_C_W3_RSSI_E_HI_WIDTH            16u
#define HNAP_RXQ_C_W3_RSSI_E_HI_MASK             0x0000FFFFu
#define HNAP_RXQ_C_W4_SUM_YG_LSB                 16u
#define HNAP_RXQ_C_W4_SUM_YG_WIDTH               16u
#define HNAP_RXQ_C_W4_SUM_YG_MASK                0xFFFF0000u
#define HNAP_RXQ_C_W4_SUM_YU_LSB                 0u
#define HNAP_RXQ_C_W4_SUM_YU_WIDTH               16u
#define HNAP_RXQ_C_W4_SUM_YU_MASK                0x0000FFFFu
#define HNAP_RXQ_C_W5_KENNUNG_LSB                16u
#define HNAP_RXQ_C_W5_KENNUNG_WIDTH              16u
#define HNAP_RXQ_C_W5_KENNUNG_MASK               0xFFFF0000u
#define HNAP_RXQ_C_W5_PROZESS_LSB                13u
#define HNAP_RXQ_C_W5_PROZESS_WIDTH              3u
#define HNAP_RXQ_C_W5_PROZESS_MASK               0x0000E000u
#define HNAP_RXQ_C_W5_NEU_LSB                    12u
#define HNAP_RXQ_C_W5_NEU_WIDTH                  1u
#define HNAP_RXQ_C_W5_NEU_MASK                   0x00001000u
#define HNAP_RXQ_C_W5_SENDUNGEN_LSB              10u
#define HNAP_RXQ_C_W5_SENDUNGEN_WIDTH            2u
#define HNAP_RXQ_C_W5_SENDUNGEN_MASK             0x00000C00u
#define HNAP_RXQ_C_W5_PLATZ_LSB                  7u
#define HNAP_RXQ_C_W5_PLATZ_WIDTH                3u
#define HNAP_RXQ_C_W5_PLATZ_MASK                 0x00000380u
#define HNAP_RXQ_C_W5_VERLOREN_LSB               4u
#define HNAP_RXQ_C_W5_VERLOREN_WIDTH             3u
#define HNAP_RXQ_C_W5_VERLOREN_MASK              0x00000070u
#define HNAP_RXQ_C_W5_MASKE_LSB                  0u
#define HNAP_RXQ_C_W5_MASKE_WIDTH                3u
#define HNAP_RXQ_C_W5_MASKE_MASK                 0x00000007u
#define HNAP_RXQ_C_W5_RA_RACH_TIMING_LSB         16u
#define HNAP_RXQ_C_W5_RA_RACH_TIMING_WIDTH       16u
#define HNAP_RXQ_C_W5_RA_RACH_TIMING_MASK        0xFFFF0000u
#define HNAP_RXQ_C_W5_SOND_NUTZER_LSB            16u
#define HNAP_RXQ_C_W5_SOND_NUTZER_WIDTH          6u
#define HNAP_RXQ_C_W5_SOND_NUTZER_MASK           0x003F0000u
#define HNAP_RXQ_C_TYPE_DL_UNICAST     0u
#define HNAP_RXQ_C_TYPE_DL_BROADCAST   1u
#define HNAP_RXQ_C_TYPE_UL_DATA        4u
#define HNAP_RXQ_C_TYPE_TON            8u
#define HNAP_RXQ_C_TYPE_SOND           9u
#define HNAP_RXQ_C_TYPE_SW             10u
#define HNAP_RXQ_C_TYPE_SB             11u
#define HNAP_RXQ_C_TYPE_RA             12u
#define HNAP_RXQ_C_VERLOREN_GUELTIG              0u
#define HNAP_RXQ_C_VERLOREN_FENSTER              1u
#define HNAP_RXQ_C_VERLOREN_STAU                 2u
#define HNAP_RXQ_C_VERLOREN_AUFTRAG              3u
#define HNAP_RXQ_C_VERLOREN_DEKODER              4u
#define HNAP_RXQ_C_VERLOREN_NICHT_HOERBAR        5u
#define HNAP_RXQ_C_KAND_SE0                      0u
#define HNAP_RXQ_C_KAND_SE1                      1u
#define HNAP_RXQ_C_KAND_SE2                      2u
#define HNAP_RXQ_C_KAND_SE01                     3u
#define HNAP_RXQ_C_KAND_SE012                    4u
#define HNAP_RXQ_C_KENNUNGSART_EK                0u
#define HNAP_RXQ_C_KENNUNGSART_RUNDSENDUNG       1u
#define HNAP_RXQ_C_KENNUNGSART_ANMELDEANTWORT    2u
#define HNAP_RXQ_C_KENNUNGSART_GRUPPE            3u
#define HNAP_RXQ_C_TREFFER_BYTES                 8u
#define HNAP_RXQ_C_TON_BYTES                     52u
#define HNAP_RXQ_C_SB_BYTES                      8u
#define HNAP_RXQ_C_RA_BYTES                      5u
#define HNAP_RXQ_C_TREFFER_BLOCK_LO_WORT         0u
#define HNAP_RXQ_C_TREFFER_BLOCK_LO_LSB          0u
#define HNAP_RXQ_C_TREFFER_BLOCK_LO_WIDTH        32u
#define HNAP_RXQ_C_TREFFER_BLOCK_LO_MASK         0xFFFFFFFFu
#define HNAP_RXQ_C_TREFFER_BLOCK_HI_WORT         1u
#define HNAP_RXQ_C_TREFFER_BLOCK_HI_LSB          0u
#define HNAP_RXQ_C_TREFFER_BLOCK_HI_WIDTH        4u
#define HNAP_RXQ_C_TREFFER_BLOCK_HI_MASK         0x0000000Fu
#define HNAP_RXQ_C_TREFFER_KAND_WORT             1u
#define HNAP_RXQ_C_TREFFER_KAND_LSB              8u
#define HNAP_RXQ_C_TREFFER_KAND_WIDTH            3u
#define HNAP_RXQ_C_TREFFER_KAND_MASK             0x00000700u
#define HNAP_RXQ_C_TREFFER_KENNUNGSART_WORT      1u
#define HNAP_RXQ_C_TREFFER_KENNUNGSART_LSB       16u
#define HNAP_RXQ_C_TREFFER_KENNUNGSART_WIDTH     2u
#define HNAP_RXQ_C_TREFFER_KENNUNGSART_MASK      0x00030000u
#define HNAP_RXQ_C_TON_MASKE_BYTE                0u
#define HNAP_RXQ_C_TON_MASKE_BYTES               6u
#define HNAP_RXQ_C_TON_PEGEL_BYTE                6u
#define HNAP_RXQ_C_TON_PEGEL_BYTES               44u
#define HNAP_RXQ_C_TON_RAUSCH_BYTE               50u
#define HNAP_RXQ_C_TON_RAUSCH_BYTES              2u

#endif /* HNAP_REGS_H */
