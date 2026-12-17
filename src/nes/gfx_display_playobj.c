/* Seawolf II NES port - play object pass (bank 1).
 *
 * NOT generated: hand-written code in the bank-1 module class
 * (gfx_display_* -> build.ps1 compiles it with -Wf-bo1 into _CODE_1, the
 * switchable bank mapped at $8000).  The play chip-object layer is the
 * largest block of per-frame display code; keeping it here leaves the
 * fixed bank for game logic/sound.  The fixed bank is always mapped, so
 * these functions may call fixed-bank helpers; the caller in
 * nes_display.c maps bank 1 (SWITCH_ROM(1)) around playobj_frame() so
 * that the sprite tables of gfx_display_lsub.c and this code are visible.
 *
 * Art / tables: gfx_display_lsub.c (tools/gen_nes_sprites.py).
 * Model: docs/PLAY_OBJECTS_SPEC.md, verified against the golden traces
 * with lead_probe_out/playre/render.py.
 */
#include <stdint.h>
#include "gfx_display_playobj.h"
#include "gfx_display_lsub.h"
#include "gfx_display_play.h"
#include "../game_logic.h"

#define SHOT0_ENTRY 0u
#define SHIP_ENTRY  8u
#define SHIP_STRIDE 6u
#define MINE_ENTRY  26u
#define MINE_POOL   16u      /* entries 26..40 plus 63 for mines + bursts */
#define CLOUD_ENTRY 41u
#define LSUB_ENTRY  49u
#define PSUB_ENTRY  56u
#define ART_NONE    0xFFu

/* OAM shadow page (GBDK: _shadow_OAM at $0200) */
#define OAMB ((volatile uint8_t *)0x0200)

/* ---- 0.8x frame-fit x mapping ------------------------------------------
 * NES pixel X shows Atari column floor((5*X+2)/4); the inverse accepted
 * mapping is X = round(4*xa/5).  x_atari() computes it without a divide
 * for 0 <= x <= 319: q = (205*x)>>10 == x/5, remainder table
 * round(4r/5) = {0,1,2,2,3}.  xa_to_nes() mirrors it for signed art-box
 * positions (negative -> off the left edge, >319 -> 256 off the right). */
static const uint8_t x_round5[5] = { 0, 1, 2, 2, 3 };

static int16_t x_atari(uint16_t x) {
    uint16_t p = (uint16_t)((x << 7) + (x << 6) + (x << 3) + (x << 2) + x);
    uint8_t q = (uint8_t)(p >> 10);
    uint8_t r = (uint8_t)(x - ((uint16_t)q << 2) - q);
    return (int16_t)(((uint16_t)q << 2) + x_round5[r]);
}

static int16_t xa_to_nes(int16_t xa) {
    if (xa > 319) return 256;
    if (xa < 0) {
        int16_t n = (int16_t)(-xa);
        if (n > 319) n = 319;
        return (int16_t)(-x_atari((uint16_t)n));
    }
    return x_atari((uint16_t)xa);
}

static void oam_put(uint8_t i, uint8_t y, uint8_t tile, uint8_t prop, uint8_t x) {
    volatile uint8_t *o = OAMB + (uint8_t)(i << 2);
    o[0] = y;
    o[1] = tile;
    o[2] = prop;
    o[3] = x;
}

static void oam_off(uint8_t i) {
    OAMB[(uint8_t)(i << 2)] = 248u;
}

/* ---- moving player submarines from the Atari frame art ------------------
 * $308D (left black sub) / $308E (right gold sub) hold Atari frame x
 * units: the playfield boat art box starts at frame x = 2*px - 128 (64 px
 * wide).  The old sx8(px) origin drew at 0.8*px = HALF the Atari travel
 * (user bug 2026-12-17: P1 reachable only ~65% right / ~90% left).
 * Art tables were lifted at px = 96 / 160, so origin = xa_to_nes(2*px-128)
 * - artmin (3 / 2).  A column whose X is -1..-7 is drawn with the
 * generated shifted clip tile at X=0; further columns hide. */
void subs_draw(void) {
    uint8_t i;
    for (i = 0; i < 2u; i++) {
        uint8_t px = sw_st[ST_PX0 + i];
        if (po_sub_px_drawn[i] == px) continue;
        {
            int16_t xa = (int16_t)((int16_t)px * 2 - 128);
            uint8_t artmin = (i == 0u) ? (uint8_t)GFX_LSUB_ARTMIN : (uint8_t)GFX_PSUB_ARTMIN;
            int16_t x0 = (int16_t)(xa_to_nes(xa) - (int16_t)artmin);
            uint8_t e = (i == 0u) ? LSUB_ENTRY : PSUB_ENTRY;
            uint8_t y = (i == 0u) ? (uint8_t)GFX_LSUB_Y0 : (uint8_t)GFX_PSUB_Y0;
            uint8_t base = (i == 0u) ? (uint8_t)GFX_LSUB_BASE : (uint8_t)GFX_PSUB_BASE;
            uint8_t prop = (i == 0u) ? (uint8_t)GFX_LSUB_PROPS : (uint8_t)GFX_PSUB_PROPS;
            const unsigned char *clip = (i == 0u) ? gfx_lsub_clip : gfx_psub_clip;
            uint8_t c;
            for (c = 0; c < 7u; c++) {
                int16_t X = (int16_t)(x0 + (int16_t)(c << 3));
                if (X >= 0 && X <= 255) {
                    oam_put((uint8_t)(e + c), y, (uint8_t)(base + (c << 1)), prop, (uint8_t)X);
                } else if (X < 0 && X >= -7) {
                    uint8_t ct = clip[(uint8_t)((c << 3) + (uint8_t)(-X))];
                    if (ct != 0xFFu) oam_put((uint8_t)(e + c), y, ct, prop, 0u);
                    else oam_off((uint8_t)(e + c));
                } else {
                    oam_off((uint8_t)(e + c));
                }
            }
            po_sub_px_drawn[i] = px;
        }
    }
}

/* ---- wave-row mines + playfield-explosion bursts (DL rows 13-18) ------
 * Round 3: the wave-row tracker (gs_wave_k), the destroyed-mine mask
 * (gs_wave_dead) and the records live in the shared logic (src/objects.c)
 * and update every game frame, so scene uploads no longer lose scroll
 * steps.  Mine copy n of pair p is at frame x = 8*(off - k + 10n) - 32 + 2c
 * (off = 47 for pairs 0/2, -73 for pair 1); art at x+2..x+11.  A record
 * (ptr lo/hi in $305A/$3062, bucket $306A = pair+3) draws the burst cells
 * 4F/50 top and 51/52 bottom at cells w+1, w+2 where w = ptr - template - 2
 * (top-row relative); its second $12E3 call is 40 cells away (+40 for
 * bucket 4, else -40).  All mine + burst sprites share a 16-entry OAM pool
 * (26..40 and 63); the pool is rebuilt only when the mine/burst signature
 * changes (scroll step, destroyed mask, active record). */
static uint8_t mine_wc[3], mine_dead_prev[3], mine_rec_prev, mine_cnt, mine_valid;
/* Change detection is 7 byte compares per frame (3 wave counters, 3 dead
 * masks, 1 active-record mask); the 33-byte record/state signature of the
 * first round-3 cut cost ~1k cycles/frame and broke 60 Hz.  The wave k can
 * only change on a presentation step, which also steps the counters; the
 * dead mask and the record set only change at record creation/clear. */
uint8_t mines_need_redraw(void) {
    uint8_t i, ch = 0u;
    if (!mine_valid) return 1u;
    for (i = 0u; i < 3u; i++) {
        if (mine_wc[i] != sw_st[ST_HSCROL0 + 3u + i]) ch = 1u;
        if (mine_dead_prev[i] != gs_wave_dead[i]) ch = 1u;
    }
    if (mine_rec_prev != gs_rec_active) ch = 1u;
    return ch;
}

static void mines_save(void) {
    uint8_t i;
    for (i = 0u; i < 3u; i++) {
        mine_wc[i] = sw_st[ST_HSCROL0 + 3u + i];
        mine_dead_prev[i] = gs_wave_dead[i];
    }
    mine_rec_prev = gs_rec_active;
    mine_valid = 1u;
}

/* OAM write into the 16-entry pool (26..40 + 63); no function calls */
#define POOL_PUT(yv, tv, pv, xv) do {                                         \
        if (cnt < MINE_POOL) {                                                \
            uint8_t e = (cnt < 15u) ? (uint8_t)(MINE_ENTRY + cnt) : 63u;     \
            volatile uint8_t *o = OAMB + (uint8_t)(e << 2);                   \
            o[0] = (yv); o[1] = (tv); o[2] = (pv); o[3] = (xv);               \
            cnt++;                                                            \
        }                                                                     \
    } while (0)

void mines_draw_all(void) {
    uint8_t p, n, col, k2, slot, cnt = 0u;
    for (p = 0u; p < 3u; p++) {
        int16_t off = (p == 1u) ? (int16_t)-73 : (int16_t)47;
        uint8_t c = sw_st[ST_HSCROL0 + 3u + p];
        uint8_t y = (uint8_t)(103u + (p << 4));
        int16_t x = (int16_t)((int16_t)(off - (int16_t)gs_wave_k[p]) * 8 - 32 + (int16_t)(c << 1));
        int16_t X = 0;
        uint8_t have = 0u;
        for (n = 0u; n < 8u; n++) {
            /* copies are 80 Atari px = 64 NES px apart: one xa_to_nes per
             * pair instead of one per copy */
            if (x >= -11 && x <= 317 && !(gs_wave_dead[p] & (uint8_t)(1u << n))) {
                if (!have) { X = xa_to_nes((int16_t)(x + 2)); have = 1u; }
                else X = (int16_t)(X + 64);
                if (X >= 0 && X <= 255) {
                    POOL_PUT(y, (uint8_t)GFX_MINE_BASE, (uint8_t)GFX_MINE_PROPS, (uint8_t)X);
                } else if (X < 0 && X >= -7) {
                    uint8_t tile = gfx_mine_clip[(uint8_t)(-X)];
                    if (tile != 0xFFu)
                        POOL_PUT(y, tile, (uint8_t)GFX_MINE_PROPS, 0u);
                }
            } else if (have) {
                X = (int16_t)(X + 64);
            }
            x = (int16_t)(x + (int16_t)80);
        }
    }
    /* bursts: one pass over the 16 active-record bits (bucket 3..5 = pair) */
    for (slot = 0u; slot < 8u; slot++) {
        uint16_t ptr;
        int16_t w;
        uint8_t b, pp, c, y;
        if (!(gs_rec_active & (uint8_t)(1u << slot))) continue;
        b = sw_st[ST_REC_BKT + slot];
        if (b < 3u || b > 5u) continue;
        pp = (uint8_t)(b - 3u);
        c = sw_st[ST_HSCROL0 + 3u + pp];
        y = (uint8_t)(103u + (pp << 4));
        ptr = (uint16_t)sw_st[ST_REC_PTRLO + slot]
              | ((uint16_t)sw_st[ST_REC_PTRHI + slot] << 8);
        w = (int16_t)((int16_t)ptr - ((pp == 0u) ? (int16_t)0x287A
                                      : (pp == 1u) ? (int16_t)0x2A32 : (int16_t)0x2AFA) - 2);
        for (k2 = 0u; k2 < 2u; k2++) {
            int16_t x_cell, X;
            if (k2 == 1u) w = (int16_t)(w + ((pp == 1u) ? 40 : -40));
            x_cell = (int16_t)((int16_t)(w + 1 - (int16_t)gs_wave_k[pp]) * 8 - 32
                               + (int16_t)(c << 1));
            X = xa_to_nes((int16_t)(x_cell + (int16_t)GFX_BURST_XMIN));
            for (col = 0u; col < 2u; col++) {
                int16_t Xc = (int16_t)(X + (int16_t)(col << 3));
                if (Xc >= 0 && Xc <= 255)
                    POOL_PUT(y, (uint8_t)(GFX_BURST_BASE + (col << 1)),
                             (uint8_t)GFX_BURST_PROPS, (uint8_t)Xc);
            }
        }
    }
    /* hide only the entries that were used last time and are unused now */
    while (mine_cnt > cnt) {
        mine_cnt--;
        oam_off((mine_cnt < 15u) ? (uint8_t)(MINE_ENTRY + mine_cnt) : 63u);
    }
    mine_cnt = cnt;
}

static int16_t po_ship_raw[3];

void ships_draw(void) {
    uint8_t s;
    for (s = 0; s < 3u; s++) {
        uint8_t occ = sw_st[ST_T_OCC + s];
        uint8_t ctr = sw_st[ST_T_CTR + s];
        uint8_t art = ART_NONE;
        if (occ) {
            uint8_t type = sw_st[ST_T_TYPE + s];
            if (type && type <= 10u) {
                art = gfx_type_art[type];
                if (type == 7u) {
                    art = (ctr < 0x40u) ? 4u : (ctr < 0x80u) ? 5u : 6u;
                } else if ((type == 9u || type == 10u) && sw_st[ST_T_TIM + s] == 8u) {
                    art = gfx_type_art[type - 1u];
                }
            }
        }
        /* target art box x: shared logic tracker (src/objects.c), updated
         * every game frame so uploads cannot lose coarse scroll steps and a
         * hit frame's step is kept (the old display-side tracker read dir
         * after the scan zeroed it) */
        if (art >= GFX_SHIP_ARTS) {
            if (po_ship_art_drawn[s] != ART_NONE) {
                uint8_t e = (uint8_t)(SHIP_ENTRY + s * SHIP_STRIDE);
                uint8_t j;
                for (j = 0; j < SHIP_STRIDE; j++) oam_off((uint8_t)(e + j));
                po_ship_art_drawn[s] = ART_NONE;
            }
            continue;
        }
        {
            uint8_t ncol = gfx_ship_ncol[art];
            int16_t raw = (int16_t)(gs_ship_xb[s] + (int16_t)gfx_ship_xmin[art]);
            int16_t x0;
            uint8_t was = po_ship_art_drawn[s];
            uint8_t e = (uint8_t)(SHIP_ENTRY + s * SHIP_STRIDE);
            uint8_t y = (uint8_t)(55u + (uint8_t)(s << 4));
            uint8_t base = (uint8_t)(GFX_LSUB_BASE + gfx_ship_base[art]);
            uint8_t prop = gfx_ship_prop[art];
            uint8_t j;
            if (was == art && raw == po_ship_raw[s]) continue;
            x0 = xa_to_nes(raw);
            if (was != art) {
                for (j = 0; j < SHIP_STRIDE; j++) {
                    if (j < ncol) {
                        int16_t X = (int16_t)(x0 + (int16_t)(j << 3));
                        if (X >= 0 && X <= 255) {
                            oam_put((uint8_t)(e + j), y,
                                    (uint8_t)(base + (j << 1)), prop, (uint8_t)X);
                        } else {
                            oam_off((uint8_t)(e + j));
                        }
                    } else {
                        oam_off((uint8_t)(e + j));
                    }
                }
            } else {
                int16_t prev = po_ship_x0[s];
                for (j = 0; j < ncol; j++) {
                    int16_t Xo = (int16_t)(prev + (int16_t)(j << 3));
                    int16_t Xn = (int16_t)(x0 + (int16_t)(j << 3));
                    uint8_t i = (uint8_t)(e + j);
                    if (Xn >= 0 && Xn <= 255) {
                        if (Xo >= 0 && Xo <= 255) {
                            OAMB[(uint8_t)((i << 2) + 3u)] = (uint8_t)Xn;
                        } else {
                            oam_put(i, y, (uint8_t)(base + (j << 1)), prop, (uint8_t)Xn);
                        }
                    } else if (Xo >= 0 && Xo <= 255) {
                        oam_off(i);
                    }
                }
            }
            po_ship_art_drawn[s] = art;
            po_ship_x0[s] = x0;
            po_ship_raw[s] = raw;
        }
    }
}


static uint8_t po_shot_x[8], po_shot_band[8];

void shots_draw(void) {
    uint8_t s;
    for (s = 0; s < 8u; s++) {
        uint8_t sh = sw_st[ST_SHADOW + s];
        uint8_t bit = (uint8_t)(1u << s);
        uint8_t e = (uint8_t)(SHOT0_ENTRY + s);
        if (sh < 16u) {
            if (po_shot_shown & bit) {
                oam_off(e);
                po_shot_shown = (uint8_t)(po_shot_shown & ~bit);
            }
            continue;
        }
        {
            uint8_t band = (sh >= 0x90u) ? 0u : (sh >= 0x68u) ? 1u : 2u;
            uint8_t sx = sw_st[ST_SHOTX + s];
            if ((po_shot_shown & bit) && po_shot_band[s] == band
                && po_shot_x[s] == sx) {
                OAMB[(uint8_t)(e << 2)] = (uint8_t)(sh - 9u);  /* only y moved */
            } else {
                uint8_t tile = (band == 0u) ? (uint8_t)GFX_SHOT_BASE0
                             : (band == 1u) ? (uint8_t)GFX_SHOT_BASE1
                             : (uint8_t)GFX_SHOT_BASE2;
                int16_t bx = (int16_t)((int16_t)sx * 2 - 96);
                uint8_t prop = (s < 4u) ? (uint8_t)GFX_SHOT0_PROPS
                                        : (uint8_t)GFX_SHOT1_PROPS;
                if (bx < 0) bx = 0;
                else if (bx > 319) bx = 319;
                oam_put(e, (uint8_t)(sh - 9u), tile, prop,
                        (uint8_t)xa_to_nes(bx));
                po_shot_shown |= bit;
                po_shot_band[s] = band;
                po_shot_x[s] = sx;
            }
        }
    }
}

void clouds_draw(void) {
    uint8_t i;
    for (i = 0; i < 4u; i++) {
        uint8_t bx = sw_st[ST_BOATX + i];
        if (po_cloud_valid && po_cloud_drawn[i] == bx) continue;
        {
            int16_t X0 = xa_to_nes((int16_t)((int16_t)bx * 2 - 96));
            uint8_t e = (uint8_t)(CLOUD_ENTRY + (i << 1));
            uint8_t y = (i < 2u) ? 19u : 23u;
            uint8_t base = (uint8_t)(GFX_LSUB_BASE + gfx_cloud_base[i]);
            uint8_t col;
            for (col = 0; col < 2u; col++) {
                int16_t X = (int16_t)(X0 + (int16_t)(col << 3));
                if (X >= 0 && X <= 255) {
                    oam_put((uint8_t)(e + col), y, (uint8_t)(base + (col << 1)),
                            (uint8_t)GFX_CLOUD_PROPS, (uint8_t)X);
                } else {
                    oam_off((uint8_t)(e + col));
                }
            }
            po_cloud_drawn[i] = bx;
        }
    }
    po_cloud_valid = 1;
}

/* ---- display-side trackers: reset at every game INIT ------------------- */
void play_track_reset(void) {
    uint8_t i;
    for (i = 0; i < 3u; i++) {
        po_ship_art_drawn[i] = ART_NONE;
        po_ship_x0[i] = 0;
    }
    po_shot_shown = 0;
    gs_ship_dirty = 1u;                /* force the first ship pass */
    po_sub_px_drawn[0] = 0xFFu;
    po_sub_px_drawn[1] = 0xFFu;
    po_cloud_valid = 0;
    mine_valid = 0u;                  /* force the mine/burst pool redraw */
    mine_cnt = 0u;                    /* oam_clear_all hid entries 26..40,63 */
    po_trk_ok = 1;
}

/* ---- per-frame play object pass (called with bank 1 mapped) ------------ */
void playobj_frame(void) {
    /* game INIT (START / new round): gs_init_game resets the block, so the
     * init frame state has timer $99, divider 0, elapsed 0. */
    if (!po_trk_ok || (sw_st[ST_TIMER] == TIMER_INIT && sw_st[ST_TIMER_DIV] == 0
                       && sw_st[ST_ELAPSED] == 0)) {
        play_track_reset();
    }
    shots_draw();
    if (gs_ship_dirty) {
        ships_draw();
        gs_ship_dirty = 0u;
    }
    if (mines_need_redraw()) {
        mines_draw_all();
        mines_save();
    }
    clouds_draw();
    subs_draw();
}

