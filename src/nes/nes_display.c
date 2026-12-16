/* Seawolf II NES port - display engine (Stage 3 engine + Stage 4 object
 * layer + Stage 5 NMI upload path).
 *
 * Static scenes (title / play) come from the generated tables
 * (tools/gen_nes_display.py).  Stage 5 replaced the Stage 4 GBDK queue
 * upload (set_bkg_data/set_bkg_tiles - whose $0100 buffer collides with
 * the hardware stack) with the own-NMI flood-fill uploader
 * (nes_upload.c/nes_nmi.s): a scene switch blanks the picture, streams
 * CHR/nametable/attribute chunks across vblanks, then restores it.  The
 * HUD text rows are dirty-tile queued by nes_hud.c and drained by the
 * same NMI.  Scene palettes still go through GBDK's shadow ($0320+),
 * uploaded byte-identically to Stage 4 by the NMI's palette step.
 *
 * The Stage 4 object layer draws the ported game state on top as
 * shadow-OAM sprites: four surface boats, two player boats, eight shot
 * slots and the three target slots (including their explosion states).
 * Positions are the Atari's own state bytes mapped 1:1 into NES x (the
 * Stage 3 sc_x convention, clamped 0..248) with the G1 vertical placement
 * (gameplay row r -> y = 8 + r*8).  The NMI DMAs shadow_OAM when
 * oam_dirty is set (it used to DMA every vblank unconditionally).
 *
 * Target screen-x is a port-side proxy: the original moves targets by
 * scrolling the row's display-list window (an open RE item), so the port
 * advances a per-slot x by the validated movement model's step events (the
 * aux reload edge, signed by the slot's dir byte).  Documented in
 * docs/STAGE4_GAMEPLAY.md.
 *
 * No raster kernel; one flat 32 KiB PRG, CHR-RAM (G0 option A).  Nothing
 * in this file runs in interrupt context.
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "../game_logic.h"
#include "nes_display.h"
#include "nes_upload.h"
#include "nes_hud.h"
#include "gfx_display_title.h"
#include "gfx_display_play.h"

uint8_t disp_scene = 0;
uint16_t disp_tiles = 0;   /* 16-bit: a full 256-tile scene does not fit u8 */
uint8_t disp_oam_n = 0;

/* scene switch requested while a plan is still draining (2 = none) */
static uint8_t up_pending = 2;

/* sprite tile indices (tools/gen_nes_sprites.py order) */
#define SPR_BOAT0   0
#define SPR_BOAT1   1
#define SPR_BOAT2   2
#define SPR_BOAT3   3
#define SPR_SHOT    4
#define SPR_BURST0  5
#define SPR_BURST1  6
#define SPR_BURST2  7
#define SPR_TGT0    8                 /* + (type-1) for types 1..7 */

#define OAM_HIDE_Y  248               /* off the 240-line picture   */

/* port-side target display x (Atari surface units, 1:1 into NES x) */
static uint8_t tgt_x[3];
static uint8_t tgt_occ_prev[3];
static uint8_t tgt_aux_prev[3];

static void oam_set(uint8_t i, uint8_t y, uint8_t tile, uint8_t x) {
    shadow_OAM[i].y = y;
    shadow_OAM[i].tile = tile;
    shadow_OAM[i].prop = 0x20;            /* stage-3 convention */
    shadow_OAM[i].x = x;
}

static void oam_hide(uint8_t i) {
    shadow_OAM[i].y = OAM_HIDE_Y;
    shadow_OAM[i].tile = 0;
    shadow_OAM[i].prop = 0x20;
    shadow_OAM[i].x = 0;
}

/* Start the NMI flood-fill for `scene`: blank the picture, queue the
 * palette + plan, invalidate the HUD shadow so every owned cell is
 * re-queued against the new background. */
static void begin_scene_upload(uint8_t scene) {
    PPUMASK = 0x00;                      /* blank while flooding */
    upload_scene(scene);                /* palette shadow + plan + pal_dirty */
    disp_tiles = (scene == 0) ? GD_TITLE_CHR_TILES : GD_PLAY_CHR_TILES;
    hud_gt_base = (scene == 0) ? GD_TITLE_GT_BASE : GD_PLAY_GT_BASE;
    hud_invalidate();
}

/* The NMI finished the active plan: picture back on, OAM resynced.
 * The plan's map chunk covers the HUD rows, so any HUD tile the NMI
 * queue drained *during* the flood was overwritten by it; re-invalidate
 * every owned cell so they are re-queued against the finished scene
 * (observed 2026-12-16: without this, HUD cells written mid-upload
 * stayed at scene values forever - the shadow said "written"). */
static void finish_scene_upload(void) {
    PPUMASK = 0x1E;                     /* bg+spr on; left columns shown
                                         * (no horizontal scroll in port) */
    oam_dirty = 1;
    up_done = 0;
    if (up_pending != 2 && up_pending != disp_scene) {
        uint8_t s = up_pending;
        up_pending = 2;
        begin_scene_upload(s);
        return;                          /* its own hud_invalidate covers us */
    }
    hud_invalidate();
}

void nes_disp_init(void) {
    /* Pattern-table select: the boot/scene plans keep background art at
     * CHR $1000 (scene + HUD glyphs) and sprite art at $0000, so PPUCTRL
     * must select BG=$1000 / OBJ=$0000.  GBDK's crt0 leaves shadow_PPUCTRL
     * at $88 (NMI + PPUCTRL_SPR_CHR: BG=$0000, OBJ=$1000 - the reverse)
     * and nothing re-applies it after boot (our NMI replaced GBDK's lcd
     * ISR), so fix the shadow and write the register directly.  Without
     * this the background fetched the sprite tiles and the screen rendered
     * as monochrome garbage (user report 2026-12-16). */
    shadow_PPUCTRL = (uint8_t)((shadow_PPUCTRL & ~(PPUCTRL_BG_CHR | PPUCTRL_SPR_CHR))
                               | PPUCTRL_BG_CHR);
    PPUCTRL = shadow_PPUCTRL;

    /* Title scene, glyph CHR and the sprite patterns/palette all ride the
     * NMI uploader's boot plan; GBDK's set_sprite_* would funnel through
     * its VRAM transfer queue, which this NMI never drains (gray-screen
     * bug, 2026-12-16).  PPUMASK is still 0 here (crt0 reset state /
     * DISPLAY_OFF), so nothing partial is visible. */
    upload_boot();
    while (!up_done) {
        vsync();
    }
    up_done = 0;
    /* the boot plan floods the title scene; keep the tile-budget metric
     * honest from the first frame (begin_scene_upload updates it on every
     * scene switch afterwards) */
    disp_tiles = GD_TITLE_CHR_TILES;
    hud_gt_base = GD_TITLE_GT_BASE;   /* title HUD stream uses the title's glyphs */
    PPUMASK = 0x1E;
    hud_init();
}

/* ---- target x bookkeeping (display-side only) ---- */
static void targets_track(void) {
    uint8_t s;
    for (s = 0; s < 3; s++) {
        uint8_t occ = sw_st[ST_T_OCC + s];
        uint8_t aux = sw_st[ST_T_AUX + s];
        if (occ && !tgt_occ_prev[s]) {
            tgt_x[s] = 128;                       /* spawn at centre */
        } else if (occ && tgt_occ_prev[s]) {
            /* one movement step this frame = aux reloaded to e4e ($0AF2) */
            if (aux != tgt_aux_prev[s] && aux == sw_st[ST_T_E4E + s]) {
                uint8_t dir = sw_st[ST_T_DIR + s];
                if (dir == 0x01 && tgt_x[s] < 240) tgt_x[s]++;
                else if (dir == 0xFF && tgt_x[s] > 8) tgt_x[s]--;
            }
        }
        tgt_occ_prev[s] = occ;
        tgt_aux_prev[s] = aux;
    }
}

/* ---- per-frame object pass ---- */
static void build_oam(void) {
    uint8_t i, s, x;

    /* player boats: $308D/$308E on the two boat rows (21/23) */
    oam_set(0, (uint8_t)(8 + 21 * 8), SPR_BOAT0,
            sw_st[ST_PX0] > 248 ? (uint8_t)248 : sw_st[ST_PX0]);
    oam_set(1, (uint8_t)(8 + 23 * 8), SPR_BOAT1,
            sw_st[ST_PX1] > 248 ? (uint8_t)248 : sw_st[ST_PX1]);

    /* surface boats: $303B-$303E, provisional rows 14..17 */
    for (i = 0; i < 4; i++) {
        x = sw_st[ST_BOATX + i];
        oam_set(2 + i, 8 + (14 + i) * 8, SPR_BOAT0 + i, x > 248 ? 248 : x);
    }

    /* shots: life > 0 -> sprite rising from the boat row (Stage 3 mapping) */
    i = 6;
    for (s = 0; s < 8; s++) {
        uint8_t life = sw_st[ST_LIFE + s];
        if (!life) continue;
        uint8_t y = (uint8_t)(8 + 21 * 8);
        uint8_t rise = (uint8_t)(life >> 1);
        if (rise > 120) rise = 120;
        y = (uint8_t)(y - rise);
        x = sw_st[ST_SHOTX + s];
        oam_set(i++, y, SPR_SHOT, x > 248 ? 248 : x);
    }
    while (i < 6 + 8) oam_hide(i++);

    /* targets + explosions on rows 7/9/11 */
    i = 14;
    for (s = 0; s < 3; s++) {
        uint8_t type = sw_st[ST_T_TYPE + s];
        uint8_t tile;
        if (!sw_st[ST_T_OCC + s] || type == 0) { oam_hide(i); i++; continue; }
        if (type >= TYPE_HIT) {
            tile = (type == TYPE_HIT) ? SPR_BURST0
                 : (type == (TYPE_HIT + 1)) ? SPR_BURST1 : SPR_BURST2;
        } else {
            tile = (uint8_t)(SPR_TGT0 + type - 1);
        }
        oam_set(i++, 8 + (7 + s * 2) * 8, tile, tgt_x[s]);
    }

    disp_oam_n = 17;
}

void game_render(void) {
    uint8_t scene = (sw_os[OS_MODE] == 0) ? 1 : 0;

    if (scene != disp_scene) {
        disp_scene = scene;
        if (up_active) {
            up_pending = scene;         /* handled when the plan finishes */
        } else {
            begin_scene_upload(scene);
        }
    }

    if (up_active) {
        /* NMI store order is done-then-active, so either value seen here
         * is consistent; a completion missed in this branch is caught by
         * the up_done check below on a later frame. */
        if (up_done) {
            finish_scene_upload();
        }
        hud_update();
        return;
    }
    if (up_done) {
        finish_scene_upload();
    }

    if (scene == 1) {
        targets_track();
        build_oam();
    } else {
        /* attract: hide the object layer (title scene carries its own art) */
        uint8_t i;
        for (i = 0; i < 17; i++) oam_hide(i);
        disp_oam_n = 0;
    }
    oam_dirty = 1;                      /* NMI DMAs shadow_OAM next vblank */
    hud_update();
}