/* Seawolf II NES port - display engine (Stage 3 engine + Stage 4 object layer).
 *
 * Static scenes (title / play) come from the generated tables
 * (tools/gen_nes_display.py).  The Stage 4 object layer draws the ported
 * game state on top as shadow-OAM sprites: four surface boats, two player
 * boats, eight shot slots and the three target slots (including their
 * explosion states).  Positions are the Atari's own state bytes mapped 1:1
 * into NES x (the Stage 3 sc_x convention, clamped 0..248) with the G1
 * vertical placement (gameplay row r -> y = 8 + r*8).
 *
 * Target screen-x is a port-side proxy: the original moves targets by
 * scrolling the row's display-list window (an open RE item), so the port
 * advances a per-slot x by the validated movement model's step events (the
 * aux reload edge, signed by the slot's dir byte).  Documented in
 * docs/STAGE4_GAMEPLAY.md.
 *
 * No raster kernel, no bank switching; one flat 32 KiB PRG, CHR-RAM
 * (G0 option A).  The NMI stays GBDK's OAM-DMA path; nothing here runs in
 * interrupt context.
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "../game_logic.h"
#include "nes_display.h"
#include "gfx_display_title.h"
#include "gfx_display_play.h"
#include "gfx_sprites.h"

uint8_t disp_scene = 0;
uint8_t disp_tiles = 0;
uint8_t disp_oam_n = 0;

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

static void load_scene(const unsigned char *chr, unsigned chr_tiles,
                       const unsigned char *map, const unsigned char *attr,
                       const unsigned char *pal) {
    DISPLAY_OFF;
    set_bkg_data(0, (uint8_t)chr_tiles, chr);
    set_bkg_tiles(0, 0, 32, 30, map);
    set_bkg_attributes_nes16x16(0, 0, 16, 15, attr);
    set_bkg_palette(0, 4, pal);
    disp_tiles = (uint8_t)chr_tiles;
    DISPLAY_ON;
}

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

static void load_scene_for(uint8_t scene) {
    /* the generated scene tables live in the switchable bank (build.ps1
     * compiles gfx_display_* with -Wf-bo1); map it while the upload reads
     * them, then restore the fixed bank. */
    SWITCH_ROM(1);
    if (scene == 0) {
        load_scene(gd_title_chr, GD_TITLE_CHR_TILES, gd_title_map,
                   gd_title_attr, gd_title_pal);
    } else {
        load_scene(gd_play_chr, GD_PLAY_CHR_TILES, gd_play_map,
                   gd_play_attr, gd_play_pal);
    }
    SWITCH_ROM(0);
}

void nes_disp_init(void) {
    static const uint8_t spal[4] = { 0x0F, 0x30, 0x17, 0x12 };
    set_sprite_palette(0, 1, spal);
    set_sprite_data(0, GFX_SPR_TILES, gfx_spr_chr);
    SHOW_SPRITES;
    load_scene_for(0);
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
        load_scene_for(scene);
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
    /* GBDK's NMI DMAs shadow_OAM into hardware OAM each vblank */
}