/* Seawolf II NES port - Stage 5 HUD text rows (NES-only).
 *
 * The HUD occupies nametable cells (NT row = Atari visible row + 1):
 *   NT 25 (vis 24): SCORE / TIME / SCORE labels, inverse-video with a filled
 *                   inverse-blank pad cell on each end (cols 4-10, 18-23,
 *                   31-37).
 *   NT 26 (vis 25): the value row - P0 score (cols 3-10), P0 ammo pips or the
 *                   RELOAD word (12-17), the round timer (19-22), P1 pips or
 *                   RELOAD (25-30) and P1 score (31-38, two-player only).
 *   NT 20 (vis 19): the bonus message row "NEXT BONUS TIME AT <threshold>"
 *                   (cols 8-32), streamed only while the gs_msg latch is set.
 * The rank word is NOT drawn on the gameplay screen (the rank line exists on
 * the title page only - docs/atari_states.md), so it is not streamed here.
 * Cells outside the masked spans belong to the scene art and are never
 * touched here.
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
#define HUD_CELLS  63             /* owned cells (see hud_row/hud_col)     */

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

/* Owned cells, in scan order (mirror of tools/gen_nes_display.py HUD_CELLS).
 * The bake resamples the mode-2 HUD rows 1:1 and the nametable is 32 cols,
 * so Atari cols >= 32 are off-nametable and not streamed (P1 SCORE label /
 * P1 score blocks, last message digit).  Within cols 0..31:
 *   i  0..23  row 20 cols  8..31  bonus message row (gs_msg latch)
 *   i 24..30  row 25 cols  4..10  "SCORE" label (inverse + pad)
 *   i 31..36  row 25 cols 18..23  "TIME"  label (inverse + pad)
 *   i     37  row 25 col     31   P1 SCORE pad (blank)
 *   i 38..45  row 26 cols  3..10  P0 score (inverse digits + pad)
 *   i 46..51  row 26 cols 12..17  P0 pips / RELOAD
 *   i 52..55  row 26 cols 19..22  round timer (inverse digits + pad)
 *   i 56..61  row 26 cols 25..30  P1 pips / RELOAD
 *   i     62  row 26 col     31   P1 score pad (blank) */
static const uint8_t hud_row[HUD_CELLS] = {
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    25, 25, 25, 25, 25, 25, 25,
    25, 25, 25, 25, 25, 25,
    25,
    26, 26, 26, 26, 26, 26, 26, 26,
    26, 26, 26, 26, 26, 26,
    26, 26, 26, 26,
    26, 26, 26, 26, 26, 26,
    26
};
static const uint8_t hud_col[HUD_CELLS] = {
     8,  9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19,
    20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31,
     4,  5,  6,  7,  8,  9, 10,
    18, 19, 20, 21, 22, 23,
    31,
     3,  4,  5,  6,  7,  8,  9, 10,
    12, 13, 14, 15, 16, 17,
    19, 20, 21, 22,
    25, 26, 27, 28, 29, 30,
    31
};

/* Screen codes (ASCII - $20). */
static const uint8_t score_lbl[5] = { 0xB3, 0xA3, 0xAF, 0xB2, 0xA5 }; /* SCORE inv */
static const uint8_t time_lbl[4]  = { 0xB4, 0xA9, 0xAD, 0xA5 };       /* TIME  inv */
static const uint8_t reload_word[6] = { 0x32, 0x25, 0x2C, 0x2F, 0x21, 0x24 }; /* RELOAD */
/* Bonus message row, cols 8..26 ("NEXT BONUS TIME AT "), non-inverse. */
static const uint8_t msg_row[19] = {
    0x2E, 0x25, 0x38, 0x34, 0x00, 0x22, 0x2F, 0x2E, 0x35, 0x33,
    0x00, 0x34, 0x29, 0x2D, 0x25, 0x00, 0x21, 0x34, 0x00
};
#define INV_BLANK 0x80            /* inverse blank = filled block cell */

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
    if (i < 24u) {                           /* bonus message row 20 */
        uint8_t c = (uint8_t)(8u + i);
        if (!gs_msg) {
            code = BLANK_CODE;
        } else if (c < 27u) {
            code = msg_row[c - 8u];
        } else {                             /* threshold digits, e.g. 009500 */
            uint8_t d = (uint8_t)(c - 27u);
            uint8_t n;
            if (d < 2u) {
                n = bcd_nib(sw_st[ST_THR_LO + 1u], (uint8_t)(d == 0u));
            } else if (d < 4u) {
                n = bcd_nib(sw_st[ST_THR_LO], (uint8_t)(d == 2u));
            } else {
                n = 0u;
            }
            code = (uint8_t)(0x10 + n);
        }
    } else if (i < 31u) {                    /* SCORE label P0, row 25 */
        uint8_t c = (uint8_t)(4u + i - 24u);
        code = (c == 4u || c == 10u) ? INV_BLANK : score_lbl[c - 5u];
    } else if (i < 37u) {                    /* TIME label, row 25 */
        uint8_t c = (uint8_t)(18u + i - 31u);
        code = (c == 18u || c == 23u) ? INV_BLANK : time_lbl[c - 19u];
    } else if (i < 38u) {                    /* P1 SCORE pad, row 25 */
        code = BLANK_CODE;
    } else if (i < 46u) {                    /* P0 score, row 26 */
        uint8_t c = (uint8_t)(3u + i - 38u);
        if (c == 3u || c == 10u) {
            code = INV_BLANK;
        } else {
            uint8_t j = (uint8_t)(c - 4u);
            uint8_t v = sw_os[OS_SCORE + 2u * (j >> 1)];   /* hi,mid,lo */
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(j & 1u))));
        }
    } else if (i < 52u) {                    /* P0 pips / RELOAD, row 26 */
        uint8_t c = (uint8_t)(12u + i - 46u);
        if (sw_st[ST_RELOAD]) {
            code = reload_word[c - 12u];
        } else if (c < 16u) {
            uint8_t a = sw_st[ST_AMMO];
            code = ((uint8_t)(c - 12u) < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else if (i < 56u) {                    /* round timer, row 26 */
        uint8_t c = (uint8_t)(19u + i - 52u);
        if (c == 19u || c == 22u) {
            code = INV_BLANK;
        } else {
            uint8_t v = sw_st[ST_TIMER];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(c == 20u)));
        }
    } else if (i < 62u) {                    /* P1 pips / RELOAD, row 26 */
        uint8_t c = (uint8_t)(25u + i - 56u);
        if (sw_st[ST_RELOAD + 1u]) {
            code = reload_word[c - 25u];
        } else if (c < 29u) {
            uint8_t a = sw_st[ST_AMMO + 1u];
            code = ((uint8_t)(c - 25u) < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else {                                 /* P1 score pad, row 26 */
        code = BLANK_CODE;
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