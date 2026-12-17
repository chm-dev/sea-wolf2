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
 * The object layer (2026-12-17 rewrite, docs/PLAY_OBJECTS_SPEC.md §7)
 * draws the TRUE Atari play objects on top as shadow-OAM sprites:
 *   - play uses 8x16 sprites (PPUCTRL sprite-size bit set on play scene
 *     entry, cleared for the title); the title attract branch and its 8x8
 *     boats/gold sub are untouched (title still renders 8x8);
 *   - clouds  = PMG players P0-P3 ($303B-$303E HPOS, shapes $0945/$094D/
 *               $0955/$095D): 4 clouds x 2 sprite columns, behind the BG
 *               art only as far as the sprites sit on plain sky, drift
 *               +1+1-1-1 every 256 frames;
 *   - ships   = the target-slot playfield strips (types 1..7, explosion
 *               types 8/9/A): 64x16 px art boxes whose frame x follows the
 *               row's coarse scroll (dir/ctr); no sprites while off-screen;
 *   - mines   = the three scrolling wave-row pairs (glyphs $B5/$B6/$B7):
 *               x from the row's scroll step count ($307B wrap -40/+40);
 *   - shots   = P0 slots 0-3 (missiles, black $00) and P1 slots 4-7
 *               (players, gold $2A), row = shadow life ($3013+s);
 *   - banner  = type-7 spawn ($30A5 != 0): "SUPER SUB" BG rows 19-20
 *               streamed from gd_play_banner_map with a 2-chunk plan;
 *   - subs    = left black ($308D) and right gold ($308E) at frame
 *               x = 2*px - 128 (the old sx8(px) mapping was HALF the
 *               Atari travel - the P1 bug), 7 8x16 columns each.
 * All art is generated from the Atari image/charset/golden frame by
 * tools/gen_nes_sprites.py into bank 1 (gfx_display_lsub.c).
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
#include "gfx_sprites.h"
#include "gfx_title_boats.h"
#include "gfx_display_playobj.h"
#include "gfx_display_collide.h"

uint8_t disp_scene = 0;
uint16_t disp_tiles = 0;   /* 16-bit: a full 256-tile scene does not fit u8 */
uint8_t disp_oam_n = 0;

/* scene switch requested while a plan is still draining (2 = none) */
static uint8_t up_pending = 2;

/* sprite tile indices: the play object layer uses 8x16 sprite pairs in CHR
 * tiles 48..223 (gfx_display_lsub.c, bank 1): the CHR tile base of each
 * art is generated into gfx_display_lsub.h by tools/gen_nes_sprites.py. */
#define OAM_HIDE_Y  248               /* off the 240-line picture   */
#define PLAY_OAM_N  63u               /* play uses OAM entries 0..62 */

/* play object pass state (docs/PLAY_OBJECTS_SPEC.md; the pass itself is
 * bank-1 code in gfx_display_playobj.c, reset on every game INIT) */
uint8_t  po_ship_art_drawn[3];
int16_t  po_ship_x0[3];
uint8_t  po_shot_shown;
uint8_t  po_sub_px_drawn[2];
uint8_t  po_cloud_drawn[4];
uint8_t  po_cloud_valid;
uint8_t  po_trk_ok;
static uint8_t play_banner_shown;     /* nametable shows the SUPER SUB row */
static uint8_t play_banner_draining;  /* up_active is our banner plan      */

/* OAM bookkeeping (gameplay-fix 2026-12-16): the play object layer used to
 * rewrite/hide all 64 OAM entries every frame (55.9 oam_hide calls/frame =
 * 9,453 cycles with the Mesen profiler), pushing the loop past the
 * 29,780-cycle NTSC frame.  Now all 64 entries are hidden once on play
 * entry and each object group is rewritten only when its state changes. */
static uint8_t oam_play_cleared = 0;  /* play entries 0..63 already cleared  */

/* Hide all 64 OAM entries with a linear byte-pointer loop (~2k cycles).
 * 64 calls of oam_hide() cost ~10.8k cycles (169 each, SDCC struct-array
 * indexing) and on the first play frame that alone dropped the loop to
 * 30 Hz for a frame (pacing gate 2026-12-16). */
static void oam_clear_all(void) {
    volatile uint8_t *o = (volatile uint8_t *)shadow_OAM;
    uint8_t i;
    for (i = 0; i < 64u; i++) {
        o[0] = OAM_HIDE_Y;
        o[1] = 0;
        o[2] = 0x20;
        o[3] = 0;
        o += 4;
    }
}

/* ---- title attract boat animation + sprite overlay (gfx_title_boats.c) ---
 * One-way traffic, from the verified Atari title rows (TITLE_ANIMATION_PLAN
 * §1.2: HSCROL counters/LMS show visible row-pairs 6-7 and 8-9 scrolling
 * LEFT and row-pairs 10-11 scrolling RIGHT):
 *   boat 0 (rows 6-7,  y0 55): moves RIGHT-to-LEFT  (x--, re-enters right)
 *   boat 1 (rows 8-9,  y0 71): moves RIGHT-to-LEFT  (x--, re-enters right)
 *   boat 2 (rows 10-11,y0 87): moves LEFT-to-RIGHT  (x++, re-enters left)
 * There is no direction change, no pause and no re-entry from the other
 * side: a boat that leaves the screen wraps to its own entry edge (fully
 * off-screen) and keeps going the same way, so traffic is continuous.
 * Each boat moves 1 NES px on 4 of every 5 frames = 0.8 NES px/frame (the
 * 0.8x horizontal fit of the Atari's 1 px/frame = 8 px per 10 frames).
 * x is the sprite origin; the art spans [x+artmin, x+artmax].
 * The same OAM pass also draws the fixed right-hand gold submarine (image
 * rows 22..23, 14 sprites at entries 38..51, see gfx_title_boats.c) which
 * the generator lifted out of BOTH scene backgrounds: the 4 BG palettes
 * cannot hold gold+grey together (engine must keep 07/2D for the left sub
 * and HUD ink), so the gold sub uses the 3-colour sprite palette 2
 * [21,2D,07,27].  It is static; the sub builder runs for title and play. */
#define TITLE_LEFT  0u
#define TITLE_RIGHT 1u
/* direction per boat: pairs 6-9 move right-to-left, pair 10-11 left-to-right */
static const uint8_t title_boat_dir[GD_TBOAT_N] = {
    TITLE_LEFT, TITLE_LEFT, TITLE_RIGHT
};

static uint8_t title_tick;      /* 0..4: move on 4 of every 5 frames */
static int16_t title_boat_x[GD_TBOAT_N];
static uint8_t title_started;   /* 0 = first title frame not built yet */

static void title_anim_reset(void) {
    uint8_t b;
    title_tick = 0;
    title_started = 0;
    for (b = 0; b < GD_TBOAT_N; b++)
        title_boat_x[b] = (int16_t)gd_tboat_x0[b];
}

static void title_anim_step(void) {
    uint8_t b;
    title_tick++;
    if (title_tick >= 5u) title_tick = 0;
    if (title_tick == 4u) return;           /* hold on 1 of every 5 frames */
    for (b = 0; b < GD_TBOAT_N; b++) {
        int16_t x = title_boat_x[b];
        if (title_boat_dir[b] == TITLE_LEFT) {
            x--;
            if (x + (int16_t)gd_tboat_artmax[b] < 0)
                x = (int16_t)(256u - (uint16_t)gd_tboat_artmin[b]);
        } else {
            x++;
            if (x + (int16_t)gd_tboat_artmin[b] > 255)
                x = -(int16_t)(gd_tboat_artmax[b] + 1u);
        }
        title_boat_x[b] = x;
    }
}

/* OAM pass for the three moving title boats: entries 0..37 (38 8x8 sprites),
 * raw attribute 0x02 = front priority + sprite palette 2 ($3F18..$3F1B
 * uploaded by the boot plan); GBDK y = screen y - 1.
 *
 * Hand-written 6502 (inline asm, own function): the C version called the
 * per-entry helpers and multiplied (first+s)*3 for every sprite (~25.7k
 * cycles/frame), and even the helper-free C rewrite with shadow_OAM byte
 * stores cost ~12.4k cycles/frame - together with game_frame + sound that
 * still sat at ~28-29k of the 29,780-cycle NTSC frame, so the loop dropped
 * frames (stepped frames: 24 game_frames per 32 PPU frames; real-time
 * occasional overruns).  This version walks the linear descriptor table,
 * holds X = OAM byte offset, Y = descriptor offset, and needs no zero-page
 * scratch (scratch is title_oam_s[]).  The C reference is the same
 * algorithm: for each boat b (0..2): x = title_boat_x[b] + dx;
 * visible iff 0 <= x <= 255 (x_hi == 0); y = y0[b] + dy; tile =
 * GFX_SPR_TILES + tile; prop 0x02; otherwise hide (y=248,t=0,p=0x20,x=0);
 * entries 38..63 hidden (the gold sub overwrites 38..51 afterwards).
 * The tile constant is checked at compile time against the asm literal. */
typedef char title_asm_assert_gfx_spr_tiles[(GFX_SPR_TILES == 15) ? 1 : -1];
static uint8_t title_oam_s[8];   /* asm scratch: 0=OAM off, 1=boat, 2=desc off,
                                    3=sprites left, 4=y0, 5/6=boat x, 7=sprite x */

static void title_build_oam(void) {
    disp_oam_n = GD_TBOAT_SPRITES;
    __asm
        lda #0x00
        sta _title_oam_s+0
        sta _title_oam_s+2
        sta _title_oam_s+1
        jmp Ltbo_boat
Ltbo_sprite:
        ldy _title_oam_s+2
        lda _gd_tboat_desc,y
        clc
        adc _title_oam_s+5
        sta _title_oam_s+7
        lda #0x00
        adc _title_oam_s+6
        bne Ltbo_hide
        ; visible sprite: y = y0 + dy
        iny
        lda _gd_tboat_desc,y
        clc
        adc _title_oam_s+4
        ldx _title_oam_s+0
        sta 0x0200,x
        ; tile = 15 + tile
        iny
        lda _gd_tboat_desc,y
        clc
        adc #0x0F
        inx
        sta 0x0200,x
        ; prop = 0x02, x = sprite x
        lda #0x02
        inx
        sta 0x0200,x
        lda _title_oam_s+7
        inx
        sta 0x0200,x
        inx
        stx _title_oam_s+0
        jmp Ltbo_next
Ltbo_hide:
        ldx _title_oam_s+0
        lda #248
        sta 0x0200,x
        lda #0x00
        inx
        sta 0x0200,x
        lda #0x20
        inx
        sta 0x0200,x
        lda #0x00
        inx
        sta 0x0200,x
        inx
        stx _title_oam_s+0
Ltbo_next:
        lda _title_oam_s+2
        clc
        adc #0x03
        sta _title_oam_s+2
        dec _title_oam_s+3
        bne Ltbo_sprite
        inc _title_oam_s+1
Ltbo_boat:
        lda _title_oam_s+1
        cmp #0x03
        beq Ltbo_done
        asl a
        tay
        lda _title_boat_x,y
        sta _title_oam_s+5
        lda _title_boat_x+1,y
        sta _title_oam_s+6
        lda _title_oam_s+1
        tay
        lda _gd_tboat_count,y
        sta _title_oam_s+3
        lda _gd_tboat_y0,y
        sta _title_oam_s+4
        jmp Ltbo_sprite
Ltbo_done:
        ; hide the remaining OAM entries (38..63): X runs 152..252 then
        ; wraps to 0 after 26 four-byte entries
        ldx _title_oam_s+0
Ltbo_hide_loop:
        lda #248
        sta 0x0200,x
        lda #0x00
        inx
        sta 0x0200,x
        lda #0x20
        inx
        sta 0x0200,x
        lda #0x00
        inx
        sta 0x0200,x
        inx
        bne Ltbo_hide_loop
    __endasm;
}

/* Fixed right-hand gold submarine as OAM sprites, entries 38..51 (right
 * after the title boats).  Drawn for BOTH scenes every frame: in play the
 * play object layer owns entries 0..16 and hides 17..63 first, then this
 * overwrites 38..51; entries 17..37 stay hidden.  Always on-screen, raw
 * attribute 0x02 = front + sprite palette 2 [21,2D,07,27]. */
static void title_sub_build_oam(void) {
    volatile uint8_t *o = (volatile uint8_t *)shadow_OAM
                          + (uint16_t)(GD_TBOAT_SPRITES * 4u);
    uint8_t s, di = 0;
    int16_t x0 = (int16_t)gd_tsub_x0[0];
    uint8_t y0 = gd_tsub_y0[0];
    for (s = 0; s < GD_TSUB_SPRITES; s++) {
        uint8_t dx = gd_tsub_desc[di];
        uint8_t dy = gd_tsub_desc[di + 1u];
        uint8_t tile = gd_tsub_desc[di + 2u];
        di += 3u;
        o[0] = (uint8_t)(y0 + dy);
        o[1] = (uint8_t)(GFX_SPR_TILES + tile);
        o[2] = GD_TBOAT_PROPS;
        o[3] = (uint8_t)(x0 + (int16_t)dx);
        o += 4;
    }
    disp_oam_n = (uint8_t)(GD_TBOAT_SPRITES + GD_TSUB_SPRITES);
}

/* Start the NMI flood-fill for `scene`: blank the picture, queue the
 * palette + plan, invalidate the HUD shadow so every owned cell is
 * re-queued against the new background. */
static void begin_scene_upload(uint8_t scene) {
    PPUMASK = 0x00;                      /* blank while flooding */
    /* Sprite size: play draws 8x16 pairs (art tiles are adjacent pairs in
     * bank 1), the title attract branch keeps the original 8x8 sprites. */
    if (scene) {
        shadow_PPUCTRL |= PPUCTRL_SPR_8X16;
    } else {
        shadow_PPUCTRL = (uint8_t)(shadow_PPUCTRL & (uint8_t)~PPUCTRL_SPR_8X16);
    }
    PPUCTRL = shadow_PPUCTRL;
    upload_scene(scene);                /* palette shadow + plan + pal_dirty */
    disp_tiles = (scene == 0) ? GD_TITLE_CHR_TILES : GD_PLAY_CHR_TILES;
    hud_gt_base = (scene == 0) ? GD_TITLE_GT_BASE : GD_PLAY_GT_BASE;
    if (scene == 0) title_anim_reset(); /* restart the title boat animation */
    oam_play_cleared = 0;               /* new scene: re-hide play entries once */
    po_shot_shown = 0;
    play_banner_shown = 0;              /* fresh play nametable has no banner  */
    play_banner_draining = 0;
    po_trk_ok = 0;                      /* trackers restart on the first frame */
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
    /* HUD cells were overwritten by the map chunk: re-queue them all (the
     * incremental scan in nes_hud.c sweeps the 73 cells in 12-cell slices
     * over the following frames, so no single frame pays for a full scan). */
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
    title_anim_reset();               /* title boats start at the f1 positions */
    oam_clear_all();
    oam_dirty = 1;
}

/* ---- per-frame play object pass ---------------------------------------- */
static void play_objects(void) {
    SWITCH_ROM(1);                    /* bank-1 play object code + art */
    playobj_frame();
    SWITCH_ROM(0);
    disp_oam_n = PLAY_OAM_N;
}

/* ---- round 3: GTIA latch hook (fixed bank, called at the top of
 * game_frame while the state is still the previous displayed frame) -------
 * The latch predictor lives in bank 1 (gfx_display_collide.c) so the fixed
 * bank stays free for game logic/sound.  Output is sw_st[$3095-$309C].
 * NMI safety: the upload NMI only switches the mapper while a plan drains
 * and restores bank 0 when the plan completes.  Every plan chunk is bank 1,
 * so while a plan is active bank 1 is already mapped and no mid-plan NMI
 * switches it; only the NMI that could finish the plan restores bank 0.
 * That single window is detected (remaining plan bytes <= per-vblank
 * budget) and the latch is left zero for that frame.  With no active plan
 * the hook saves/restores _current_bank around the call. */
static uint8_t upload_could_finish(void) {
    const up_chunk_t *p = up_plan;
    uint16_t rem = 0;
    uint8_t i;
    for (i = 0; i < up_nchunks; i++, p++) {
        if (i < up_plan_idx) continue;
        rem += (i == up_plan_idx) ? (uint16_t)(p->len - up_off) : p->len;
        if (rem > up_budget) return 0;
    }
    return 1;
}

void game_latch_compute(void) {
    uint8_t cb, li;
    if (up_active) {
        if (upload_could_finish()) {
            for (li = 0; li < 8u; li++) sw_st[ST_LATCH + li] = 0;
            return;
        }
        po_collide_latch();           /* upload in progress: bank 1 mapped */
        return;
    }
    cb = CURRENT_BANK;
    SWITCH_ROM(1);
    po_collide_latch();
    SWITCH_ROM(cb);
}

/* ---- type-7 SUPER SUB banner stream (BG nametable rows 19-20) ----------
 * While $30A5 != 0 the Atari re-points DL rows 19-20 to mode-4 art at
 * $26E6/$270E (black block letters on water).  The play scene carries those
 * cells as palette 3 backdrop + 25 extra tiles (tools/gen_nes_display.py);
 * a 2-chunk plan (30 bytes <= 144 B/vblank budget -> one vblank) swaps the
 * nametable tiles on and restores the plain tiles afterwards. */
static up_chunk_t s_banner_plan[2];

static void banner_sync(void) {
    uint8_t want = (sw_st[ST_BANNER] != 0) ? 1u : 0u;
    const unsigned char *src;
    if (want == play_banner_shown) return;
    if (up_active || up_done) return;
    src = want ? gd_play_banner_map : gd_play_banner_restore;
    s_banner_plan[0].ppu = (uint16_t)(0x2000u + (GD_PLAY_BANNER_ROW0 * 32u)
                                     + GD_PLAY_BANNER_COL0);
    s_banner_plan[0].src = src;
    s_banner_plan[0].len = (uint16_t)GD_PLAY_BANNER_NCOL;
    s_banner_plan[0].bank = 1u;
    s_banner_plan[1].ppu = (uint16_t)(0x2000u + ((GD_PLAY_BANNER_ROW0 + 1u) * 32u)
                                     + GD_PLAY_BANNER_COL0);
    s_banner_plan[1].src = src + GD_PLAY_BANNER_NCOL;
    s_banner_plan[1].len = (uint16_t)GD_PLAY_BANNER_NCOL;
    s_banner_plan[1].bank = 1u;
    upload_begin(s_banner_plan, 2u);
    play_banner_draining = 1;
    play_banner_shown = want;
}

static void banner_plan_done(void) {
    up_done = 0;
    play_banner_draining = 0;
    if (up_pending != 2) {
        uint8_t sc = up_pending;
        up_pending = 2;
        begin_scene_upload(sc);
    }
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
            if (play_banner_draining) banner_plan_done();
            else finish_scene_upload();
        }
        hud_update();
        return;
    }
    if (up_done) {
        if (play_banner_draining) banner_plan_done();
        else finish_scene_upload();
    }

    if (scene == 1) {
        /* play: 8x16 sprites; hide all 64 entries once on play entry (the
         * title boats live in 0..51), then the object groups redraw only
         * when their state changes (see play_objects). */
        if (!oam_play_cleared) {
            oam_clear_all();
            po_shot_shown = 0;
            oam_play_cleared = 1;
        }
        play_objects();
        banner_sync();
    } else {
        /* attract: the title boats are the only animated objects; all other
         * OAM entries stay hidden.  First title frame = f1 art. */
        if (!title_started) {
            title_started = 1;
        } else {
            title_anim_step();
        }
        title_build_oam();
        /* attract: the right-hand gold submarine is fixed (the left one is
         * part of the title background). */
        title_sub_build_oam();
    }
    oam_dirty = 1;                      /* NMI DMAs shadow_OAM next vblank */
    hud_update();
}