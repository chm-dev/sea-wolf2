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
 *                   (25 chars, cols 4-28 of the 32-column NES screen: the
 *                   19-char text + the full 6-digit BCD threshold, centred
 *                   like the Atari's cols 8-32 of 40), streamed only while
 *                   the gs_msg latch is set.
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
#define HUD_CELLS  75             /* owned cells (see hud_row/hud_col)     */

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

/* Owned cells, in scan order (mirror of tools/gen_nes_display.py
 * HUD_CELLS, same order).  32-column re-layout 2026-12-16 - every cell is
 * inside cols 0..31 (NT row = Atari visible row + 1):
 *   i  0..24  row 20 cols  4..28  bonus message: text 0-18, 6 digits 19-24
 *   i 25..31  row 25 cols  0.. 6  [SCORE] P0 label
 *   i 32..37  row 25 cols 13..18  [TIME]      label
 *   i 38..44  row 25 cols 25..31  [SCORE] P1  label
 *   i 45..52  row 26 cols  0.. 7  P0 score: 0x80, 6 inverse digits, 0x80
 *   i 53..58  row 26 cols  8..13  P0 pips (4) + 2 blanks / RELOAD
 *   i 59..60  row 26 cols 15..16  round timer (2 inverse digits)
 *   i 61..66  row 26 cols 18..23  P1 pips (4) + 2 blanks / RELOAD
 *   i 67..74  row 26 cols 24..31  P1 score: 0x80, 6 inverse digits, 0x80
 *                                 (all blank while sw_os[OS_PLAYER] == 0) */
static const uint8_t hud_row[HUD_CELLS] = {
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    20,
    25, 25, 25, 25, 25, 25, 25,
    25, 25, 25, 25, 25, 25,
    25, 25, 25, 25, 25, 25, 25,
    26, 26, 26, 26, 26, 26, 26, 26,
    26, 26, 26, 26, 26, 26,
    26, 26,
    26, 26, 26, 26, 26, 26,
    26, 26, 26, 26, 26, 26, 26, 26
};
static const uint8_t hud_col[HUD_CELLS] = {
     4,  5,  6,  7,  8,  9, 10, 11, 12, 13, 14, 15,
    16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27,
    28,
     0,  1,  2,  3,  4,  5,  6,
    13, 14, 15, 16, 17, 18,
    25, 26, 27, 28, 29, 30, 31,
     0,  1,  2,  3,  4,  5,  6,  7,
     8,  9, 10, 11, 12, 13,
    15, 16,
    18, 19, 20, 21, 22, 23,
    24, 25, 26, 27, 28, 29, 30, 31
};

/* Screen codes (ASCII - $20). */
static const uint8_t score_lbl[5] = { 0xB3, 0xA3, 0xAF, 0xB2, 0xA5 }; /* SCORE inv */
static const uint8_t time_lbl[4]  = { 0xB4, 0xA9, 0xAD, 0xA5 };       /* TIME  inv */
static const uint8_t reload_word[6] = { 0x32, 0x25, 0x2C, 0x2F, 0x21, 0x24 }; /* RELOAD */
/* Bonus message row text ("NEXT BONUS TIME AT "), 19 chars at cols 4..22;
 * the 6 threshold digits follow at cols 23..28. */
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
    if (i < 25u) {                           /* bonus message row 20, cols 4..28 */
        uint8_t c = i;
        if (!gs_msg) {
            code = BLANK_CODE;
        } else if (c < 19u) {
            code = msg_row[c];
        } else {                             /* six BCD threshold digits, 009500 */
            uint8_t d = (uint8_t)(c - 19u);
            uint8_t n;
            if (d < 2u) {
                n = bcd_nib(sw_st[ST_THR_LO + 1u], (uint8_t)(d == 0u));
            } else if (d < 4u) {
                n = bcd_nib(sw_st[ST_THR_LO], (uint8_t)(d == 2u));
            } else {
                n = 0u;                      /* trailing 0x00 byte -> "00" */
            }
            code = (uint8_t)(0x10 + n);
        }
    } else if (i < 32u) {                    /* [SCORE] P0 label, row 25 */
        uint8_t c = (uint8_t)(i - 25u);      /* 0..6 */
        code = (c == 0u || c == 6u) ? INV_BLANK : score_lbl[c - 1u];
    } else if (i < 38u) {                    /* [TIME] label, row 25 */
        uint8_t c = (uint8_t)(i - 32u);      /* 0..5 */
        code = (c == 0u || c == 5u) ? INV_BLANK : time_lbl[c - 1u];
    } else if (i < 45u) {                    /* [SCORE] P1 label, row 25 */
        uint8_t c = (uint8_t)(i - 38u);      /* 0..6 */
        code = (c == 0u || c == 6u) ? INV_BLANK : score_lbl[c - 1u];
    } else if (i < 53u) {                    /* P0 score, row 26 cols 0..7 */
        uint8_t c = (uint8_t)(i - 45u);      /* 0..7: pad, 6 digits, pad */
        if (c == 0u || c == 7u) {
            code = INV_BLANK;
        } else {
            uint8_t j = (uint8_t)(c - 1u);   /* 0..5 */
            uint8_t v = sw_os[OS_SCORE + 2u * (j >> 1)];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(j & 1u))));
        }
    } else if (i < 59u) {                    /* P0 pips / RELOAD, row 26 8..13 */
        uint8_t c = (uint8_t)(i - 53u);      /* 0..5 */
        if (sw_st[ST_RELOAD]) {
            code = reload_word[c];
        } else if (c < 4u) {
            uint8_t a = sw_st[ST_AMMO];
            code = (c < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else if (i < 61u) {                    /* round timer, row 26 15..16 */
        uint8_t c = (uint8_t)(i - 59u);      /* 0..1 */
        uint8_t v = sw_st[ST_TIMER];
        code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(c == 0u)));
    } else if (i < 67u) {                    /* P1 pips / RELOAD, row 26 18..23 */
        uint8_t c = (uint8_t)(i - 61u);      /* 0..5 */
        if (sw_st[ST_RELOAD + 1u]) {
            code = reload_word[c];
        } else if (c < 4u) {
            uint8_t a = sw_st[ST_AMMO + 1u];
            code = (c < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else {                                 /* P1 score, row 26 cols 24..31 */
        uint8_t c = (uint8_t)(i - 67u);      /* 0..7 */
        /* $0FA6-$0FCB draws score rows only for X = $04C7..0: with
         * $04C7=0 (single player) the whole P1 score row is blank. */
        if (!sw_os[OS_PLAYER]) {
            code = BLANK_CODE;
        } else if (c == 0u || c == 7u) {
            code = INV_BLANK;
        } else {
            uint8_t j = (uint8_t)(c - 1u);
            /* P1 is the odd byte of each interleaved pair: $04C1/$04C3/$04C5. */
            uint8_t v = sw_os[OS_SCORE + 2u * (j >> 1) + 1u];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(j & 1u))));
        }
    }
    return (uint8_t)(hud_gt_base + gd_text_map[code]);
}

static void snap_reset(void);

void hud_init(void) {
    hud_qhead = 0;
    hud_qtail = 0;
    hud_overflow = 0;
    snap_reset();
    hud_invalidate();
}

/* ---- incremental HUD scan (2026-12-16 gameplay-fix) ---------------------
 * The previous hud_update() re-scanned all 73 cells on every call, and
 * nes_display.c called it for 8 "settle" frames after every signature
 * change to drain the 16-deep ring.  Those frames cost ~15.7k cycles and
 * dropped the main loop below 60 Hz (lead measurement on the previous ROM:
 * play idle 94/100 frames; the 8-frame sweep after boot ran the title at
 * 30 Hz for 8 frames).  Now:
 *  - hud_update() compares the watched state bytes with a snapshot and
 *    re-emits ONLY the affected cell group (timer 2 cells, ammo/reload 6,
 *    score 8, bonus message 23): a gameplay-change frame costs a few
 *    hundred cycles instead of a full 73-cell scan;
 *  - after hud_invalidate() (scene switch) all cells are stale and a
 *    background sweep emits at most HUD_SLICE cells per frame;  (the
 *    bonus-message group is 25 cells, so a message change also spills into
 *    the sweep when the 16-deep ring fills);
 *  - cells that do not fit in the 16-deep ring are not forgotten: the
 *    sweep resumes at the first stale cell on the next frame.
 * The NMI asm (nes_nmi.s) drains up to 6 queued cells per vblank; the ring
 * layout (HUDQ_MAX 16, slot = index & 0x0F) is unchanged. */
#define HUD_SLICE 12
static uint8_t hud_cursor = 0;      /* next cell of the background sweep   */
static uint8_t hud_sweep = 1;       /* sweep active (cells invalid)        */

/* snapshot of the watched state (exactly the bytes cell_tile() reads) */
static uint8_t snap_gt, snap_msg, snap_thr_lo, snap_thr_hi;
static uint8_t snap_score[6];
static uint8_t snap_reload[2], snap_ammo[2], snap_timer, snap_player;

static void snap_reset(void) {
    uint8_t i;
    snap_gt = hud_gt_base;
    snap_msg = gs_msg;
    snap_thr_lo = sw_st[ST_THR_LO];
    snap_thr_hi = sw_st[ST_THR_LO + 1u];
    for (i = 0; i < 6u; i++) snap_score[i] = sw_os[OS_SCORE + i];
    snap_reload[0] = sw_st[ST_RELOAD];
    snap_reload[1] = sw_st[ST_RELOAD + 1u];
    snap_ammo[0] = sw_st[ST_AMMO];
    snap_ammo[1] = sw_st[ST_AMMO + 1u];
    snap_timer = sw_st[ST_TIMER];
    snap_player = sw_os[OS_PLAYER];
}

/* emit one cell: 1 = done (queued or unchanged), 0 = ring full */
static uint8_t hud_emit(uint8_t i) {
    uint8_t t = cell_tile(i);
    if (hud_shadow[i] == t) return 1;
    if ((uint8_t)(hud_qtail - hud_qhead) >= HUDQ_MAX) {
        hud_overflow = 1;
        return 0;
    }
    {
        uint8_t slot = (uint8_t)(hud_qtail & (HUDQ_MAX - 1u));
        uint16_t addr = (uint16_t)0x2000u
                      + (uint16_t)hud_row[i] * 32u
                      + (uint16_t)hud_col[i];
        hud_qa[(uint8_t)(slot * 2u)] = (uint8_t)(addr & 0xFFu);
        hud_qa[(uint8_t)(slot * 2u + 1u)] = (uint8_t)(addr >> 8);
        hud_qt[slot] = t;
        hud_qtail = (uint8_t)(hud_qtail + 1u);
        hud_shadow[i] = t;
    }
    return 1;
}

/* emit a range; on a full ring switch to the background sweep at the cell
 * that did not fit (returns 0 so the caller stops emitting this frame) */
static uint8_t hud_group(uint8_t first, uint8_t last) {
    uint8_t i;
    for (i = first; i <= last; i++) {
        if (!hud_emit(i)) {
            hud_cursor = i;
            hud_sweep = 1;
            return 0;
        }
    }
    return 1;
}

void hud_invalidate(void) {
    uint8_t i;
    for (i = 0; i < HUD_CELLS; i++) hud_shadow[i] = -1;
    hud_cursor = 0;
    hud_sweep = 1;
    snap_reset();
}

void hud_update(void) {
    /* The HUD is streamed in BOTH scenes (title + play): the title's baked
     * HUD rows are masked by the generator at the 32-col HUD cells, so the
     * runtime text lands there without punching the art (2026-12-16: the
     * title HUD was previously the old baked 40-col copy, shifted right). */
    if (hud_gt_base != snap_gt) {
        /* glyph base changed (scene switch): everything is stale */
        hud_invalidate();
        return;
    }
    if (hud_sweep) {
        uint8_t n;
        for (n = 0; n < HUD_SLICE; n++) {
            uint8_t i = hud_cursor;
            if (!hud_emit(i)) break;           /* ring full: retry next frame */
            i++;
            if (i >= HUD_CELLS) { i = 0; hud_sweep = 0; }
            hud_cursor = i;
            if (!hud_sweep) break;
        }
        snap_reset();                          /* baseline = current state */
        return;
    }
    /* targeted group updates, in cell order */
    if (gs_msg != snap_msg || sw_st[ST_THR_LO] != snap_thr_lo
        || sw_st[ST_THR_LO + 1u] != snap_thr_hi) {
        snap_msg = gs_msg;
        snap_thr_lo = sw_st[ST_THR_LO];
        snap_thr_hi = sw_st[ST_THR_LO + 1u];
        if (!hud_group(0, 24)) return;
    }
    if (sw_os[OS_SCORE] != snap_score[0] || sw_os[OS_SCORE + 2] != snap_score[2]
        || sw_os[OS_SCORE + 4] != snap_score[4]) {
        snap_score[0] = sw_os[OS_SCORE];
        snap_score[2] = sw_os[OS_SCORE + 2];
        snap_score[4] = sw_os[OS_SCORE + 4];
        if (!hud_group(45, 52)) return;
    }
    if (sw_st[ST_RELOAD] != snap_reload[0] || sw_st[ST_AMMO] != snap_ammo[0]) {
        snap_reload[0] = sw_st[ST_RELOAD];
        snap_ammo[0] = sw_st[ST_AMMO];
        if (!hud_group(53, 58)) return;
    }
    if (sw_st[ST_TIMER] != snap_timer) {
        snap_timer = sw_st[ST_TIMER];
        if (!hud_group(59, 60)) return;
    }
    if (sw_st[ST_RELOAD + 1u] != snap_reload[1]
        || sw_st[ST_AMMO + 1u] != snap_ammo[1]) {
        snap_reload[1] = sw_st[ST_RELOAD + 1u];
        snap_ammo[1] = sw_st[ST_AMMO + 1u];
        if (!hud_group(61, 66)) return;
    }
    if (sw_os[OS_PLAYER] != snap_player
        || sw_os[OS_SCORE + 1] != snap_score[1] || sw_os[OS_SCORE + 3] != snap_score[3]
        || sw_os[OS_SCORE + 5] != snap_score[5]) {
        snap_player = sw_os[OS_PLAYER];
        snap_score[1] = sw_os[OS_SCORE + 1];
        snap_score[3] = sw_os[OS_SCORE + 3];
        snap_score[5] = sw_os[OS_SCORE + 5];
        if (!hud_group(67, 74)) return;
    }
}