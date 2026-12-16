/* Seawolf II NES port - Stage 5 HUD text rows (NES-only).
 *
 * The HUD occupies nametable cells on rows 16/21/26/27 (Atari text rows
 * 15/20/25/26 - see docs/STAGE5_FLOW.md): rank + high score (row 16),
 * the "NEXT BONUS TIME AT ..." message + threshold (row 21), the SCORE/TIME
 * labels (row 26) and the value row: both players' six score digits, the
 * round timer, ammo pips and the RELOAD word (row 27).  Cells outside the
 * masked spans belong to the scene art and are never touched here.
 *
 * hud_update() runs every frame from game_render(): it computes the tile
 * each owned cell should show from the mirrored Atari state (sw_st/sw_os/
 * gs_msg) and queues only the cells that changed into a 16-deep ring
 * (head/tail indices; producer = main code, consumer = the NMI asm, which
 * drains up to HUD_DRAIN entries per vblank).  When the ring is full the
 * cell keeps its stale shadow value and is retried next frame, so thequeue
 * can never overflow.  A scene switch calls hud_invalidate() so every
 * owned cell is re-queued against the freshly uploaded background.
 *
 * Glyph tiles: screen code -> tile via gd_text_map[] (gfx_text.c), tile =
 * GT_BASE + map[code]; code 0 maps to the blank glyph (tile GT_BASE).
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "../game_logic.h"
#include "nes_hud.h"
#include "gfx_text.h"

#define HUDQ_MAX   16             /* ring depth (power of two)             */
#define HUD_CELLS  76             /* owned cells (see hud_row/hud_col)     */

/* Ring: producer (main) writes tail, consumer (NMI asm) reads head.
 * volatile is REQUIRED: the NMI advances hud_qhead (and can drain slots)
 * between any two instructions of hud_update; without it SDCC may cache
 * head/tail across the loop and corrupt the ring (see nes_hud.h). */
volatile uint8_t hud_qhead = 0;
volatile uint8_t hud_qtail = 0;
volatile uint8_t hud_qa[HUDQ_MAX * 2];     /* interleaved PPU addr lo/hi per slot  */
volatile uint8_t hud_qt[HUDQ_MAX];         /* tile per slot                        */
volatile uint8_t hud_overflow = 0;         /* sticky: a frame left cells unqueued  */

/* Currently displayed tile per owned cell (-1 = unknown/invalid).  NOT a
 * uint8 0xFF sentinel: a full 256-tile scene puts real tiles at index 255
 * (e.g. the TIME label's first glyph at GD_PLAY_GT_BASE+47), which a 0xFF
 * "invalid" marker would match and skip forever (flow check "HUD row25:
 * TIME label", 2026-12-16 scene-decode fix). */
static int16_t hud_shadow[HUD_CELLS];

/* Owned cells, in scan order:
 *   i  0.. 6  row 16 cols  1.. 7  rank word
 *   i  7..12  row 16 cols 25..30 high score (6 digits)
 *   i 13..34  row 21 cols  5..26 message (18) + threshold (4)
 *   i 35..39  row 26 cols  1.. 5  "SCORE" (inverse)
 *   i 40..43  row 26 cols 12..15  "TIME"  (inverse)
 *   i 44..75  row 27 cols  0..31 value row */
static const uint8_t hud_row[HUD_CELLS] = {
    16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    21, 21, 21, 21, 21, 21, 21, 21, 21, 21, 21, 21,
    21, 21, 21, 21, 21, 21, 21, 21, 21, 21,
    26, 26, 26, 26, 26, 26, 26, 26, 26,
    27, 27, 27, 27, 27, 27, 27, 27, 27, 27, 27, 27,
    27, 27, 27, 27, 27, 27, 27, 27, 27, 27, 27, 27,
    27, 27, 27, 27, 27, 27, 27, 27
};
static const uint8_t hud_col[HUD_CELLS] = {
     1,  2,  3,  4,  5,  6,  7,
    25, 26, 27, 28, 29, 30,
     5,  6,  7,  8,  9, 10, 11, 12, 13, 14, 15, 16,
    17, 18, 19, 20, 21, 22, 23, 24, 25, 26,
     1,  2,  3,  4,  5,
    12, 13, 14, 15,
     0,  1,  2,  3,  4,  5,  6,  7,  8,  9, 10, 11, 12,
    13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25,
    26, 27, 28, 29, 30, 31
};

/* Screen codes (ASCII - $20). */
static const uint8_t rank_admiral[7] = { 0x21, 0x24, 0x2D, 0x29, 0x32, 0x21, 0x2C };
static const uint8_t rank_ensign[7]  = { 0x25, 0x2E, 0x33, 0x29, 0x27, 0x2E, 0x00 };
static const uint8_t bonus_msg[18] = {
    0x2E, 0x25, 0x38, 0x34, 0x00,             /* N E X T _ */
    0x22, 0x2F, 0x2E, 0x35, 0x33, 0x00,       /* B O N U S _ */
    0x34, 0x29, 0x2D, 0x25, 0x00,             /* T I M E _ */
    0x21, 0x34                                 /* A T */
};
static const uint8_t score_lbl[5] = { 0xB3, 0xA3, 0xAF, 0xB2, 0xA5 }; /* SCORE inv */
static const uint8_t time_lbl[4]  = { 0xB4, 0xA9, 0xAD, 0xA5 };       /* TIME  inv */
static const uint8_t reload_word[6] = { 0x32, 0x25, 0x2C, 0x2F, 0x21, 0x24 }; /* RELOAD */

/* HUD glyph tiles live at the tail of the play scene's pattern table
 * (tools/gen_nes_display.py emits them after the scene tiles); the base is
 * per scene, so it is a variable, not the old fixed GT_BASE.  Title scene:
 * unused (attract streams no text). */
uint8_t hud_gt_base = 0;

#define BLANK_CODE 0x00
#define BLANK_TILE ((uint8_t)(hud_gt_base + gd_text_map[BLANK_CODE]))

/* BCD byte -> tile-ready screen code; nibbles > 9 clamp to 9. */
static uint8_t bcd_nib(uint8_t v, uint8_t hi) {
    uint8_t n = hi ? (uint8_t)(v >> 4) : (uint8_t)(v & 0x0F);
    if (n > 9u) n = 9u;
    return n;
}

static uint8_t cell_tile(uint8_t i) {
    uint8_t code;
    if (i < 7u) {                              /* rank word, row 16 */
        code = (sw_os[OS_LEVEL] == 1u) ? rank_ensign[i] : rank_admiral[i];
    } else if (i < 13u) {                     /* high score, row 16 */
        uint8_t k = (uint8_t)(i - 7u);        /* 0 = leftmost digit */
        uint8_t v = sw_os[OS_BEST + 2u - (uint8_t)(k >> 1)]; /* hi..lo */
        code = (uint8_t)(0x10 + bcd_nib(v, (uint8_t)(!(k & 1u))));
    } else if (i < 35u) {                     /* bonus message row 21 */
        if (!gs_msg) return BLANK_TILE;
        uint8_t j = (uint8_t)(i - 13u);
        if (j < 18u) return (uint8_t)(hud_gt_base + gd_text_map[bonus_msg[j]]);
        j -= 18u;                             /* threshold digits 0..3 */
        uint8_t v = (j < 2u) ? sw_st[ST_THR_LO + 1u] : sw_st[ST_THR_LO];
        code = (uint8_t)(0x10 + bcd_nib(v, (uint8_t)(!(j & 1u))));
    } else if (i < 40u) {                     /* SCORE label */
        code = score_lbl[i - 35u];
    } else if (i < 44u) {                     /* TIME label */
        code = time_lbl[i - 40u];
    } else {                                  /* value row 27 */
        /* layout: c0-5 P0 score | c6-11 P1 score | c12-13 gap |
         * c14-15 timer | c16 gap | c17-20 P0 pips | c21-24 P1 pips |
         * c25 gap | c26-31 RELOAD word */
        uint8_t j = (uint8_t)(i - 44u);
        if (j < 6u) {                         /* P0 score, inverse digits */
            uint8_t v = sw_os[OS_SCORE + 2u * (j >> 1)];       /* hi,mid,lo */
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(j & 1u))));
        } else if (j < 12u) {                /* P1 score (six digits) */
            uint8_t k = (uint8_t)(j - 6u);
            uint8_t v = sw_os[OS_SCORE + 1u + 2u * (k >> 1)];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(k & 1u))));
        } else if (j < 14u) {                /* gap cols 12-13 */
            code = BLANK_CODE;
        } else if (j < 16u) {                /* round timer, inverse */
            uint8_t v = sw_st[ST_TIMER];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(j == 14u)));
        } else if (j < 17u) {                /* gap col 16 */
            code = BLANK_CODE;
        } else if (j < 21u) {                /* P0 ammo pips (cols 17-20) */
            uint8_t a = sw_st[ST_AMMO];
            code = ((uint8_t)(j - 17u) < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else if (j < 25u) {                /* P1 ammo pips (cols 21-24) */
            uint8_t a = sw_st[ST_AMMO + 1u];
            code = ((uint8_t)(j - 21u) < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else if (j < 26u) {                /* gap col 25 */
            code = BLANK_CODE;
        } else {                              /* RELOAD word (cols 26-31) */
            code = (sw_st[ST_RELOAD] || sw_st[ST_RELOAD + 1u])
                     ? reload_word[j - 26u] : BLANK_CODE;
        }
    }
    return (uint8_t)(hud_gt_base + gd_text_map[code]);
}

void hud_init(void) {
    hud_qhead = 0;
    hud_qtail = 0;
    hud_overflow = 0;
    hud_invalidate();
}

void hud_invalidate(void) {
    uint8_t i;
    for (i = 0; i < HUD_CELLS; i++) hud_shadow[i] = -1;
}

void hud_update(void) {
    /* Attract/title: the scene upload owns the whole nametable (its art
     * fills the HUD rows), so the HUD must not write anything - queueing
     * blanks here would punch holes in the title screen.  Stale play-mode
     * cells are cleared by the scene switch itself. */
    if (sw_os[OS_MODE] != 0u) return;
    uint8_t i;
    for (i = 0; i < HUD_CELLS; i++) {
        uint8_t t = cell_tile(i);
        if (hud_shadow[i] != t) {
            if ((uint8_t)(hud_qtail - hud_qhead) < HUDQ_MAX) {
                uint8_t slot = (uint8_t)(hud_qtail & (HUDQ_MAX - 1u));
                uint16_t addr = (uint16_t)0x2000u
                              + (uint16_t)hud_row[i] * 32u
                              + (uint16_t)hud_col[i];
                hud_qa[(uint8_t)(slot * 2u)] = (uint8_t)(addr & 0xFFu);
                hud_qa[(uint8_t)(slot * 2u + 1u)] = (uint8_t)(addr >> 8);
                hud_qt[slot] = t;
                hud_qtail = (uint8_t)(hud_qtail + 1u);
                hud_shadow[i] = t;
            } else {
                hud_overflow = 1;      /* retry next frame (shadow kept) */
            }
        }
    }
}