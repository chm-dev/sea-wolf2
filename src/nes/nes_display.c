/* Seawolf II NES port - Stage 3 display engine (NES-only).
 *
 * Renders the generated scene data (tools/gen_nes_display.py) and provides the
 * dirty-tile streaming path plus the shadow-OAM PMG set.  No raster kernel, no
 * bank switching: one flat 32 KiB PRG, CHR-RAM, default mapper (G0 option A).
 *
 * Moving rows: the measured all-states workload (10,524 distinct moving tiles,
 * assets/atari/extracted/display_variants.json) is far above the 512-tile /
 * 8 KiB CHR budget, so full per-position pre-shifted CHR for all eight HSCROL
 * row-pairs is infeasible; even one row's four fine variants (128 tiles) do
 * not fit beside a ~256-tile scene.  The engine therefore ships the
 * dirty-tile streamer (disp_set_tile / disp_flush) that Stage 4 drives for the
 * moving content, and applies the pre-shifted scroll strip only when the
 * generator found room for it (GD_*_SCROLL_VARIANTS).  See docs/STAGE3_DISPLAY.md.
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "nes_display.h"
#include "gfx_display_title.h"
#include "gfx_display_play.h"

uint8_t disp_scene = 0;
uint8_t disp_scroll = 0;
uint8_t disp_tiles = 0;
uint8_t disp_oam_n = 0;

#define SCROLL_ROW_G 21                    /* gameplay row of the demo row */
#define SCROLL_ROW_N (SCROLL_ROW_G + 1)   /* NES nametable row */

/* dirty-tile stream: at most DISP_FLUSH_MAX tiles per frame (vblank budget) */
#define DISP_FLUSH_MAX 16
static uint8_t dirty_x[DISP_FLUSH_MAX];
static uint8_t dirty_y[DISP_FLUSH_MAX];
static uint8_t dirty_t[DISP_FLUSH_MAX];
static uint8_t dirty_n = 0;

void disp_set_tile(uint8_t x, uint8_t y, uint8_t tile) {
    if (dirty_n < DISP_FLUSH_MAX) {
        dirty_x[dirty_n] = x;
        dirty_y[dirty_n] = y;
        dirty_t[dirty_n] = tile;
        dirty_n++;
    }
}

static void disp_flush(void) {
    uint8_t i;
    for (i = 0; i < dirty_n; i++) {
        set_bkg_tile_xy(dirty_x[i], dirty_y[i], dirty_t[i]);
    }
    dirty_n = 0;
}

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

static void load_oam(const unsigned char *oam, uint8_t n) {
    uint8_t i;
    for (i = 0; i < 64; i++) {
        if (i < n) {
            shadow_OAM[i].y = oam[i * 4 + 0];
            shadow_OAM[i].tile = oam[i * 4 + 1];
            shadow_OAM[i].prop = oam[i * 4 + 2];
            shadow_OAM[i].x = oam[i * 4 + 3];
        } else {
            shadow_OAM[i].y = 0;
            shadow_OAM[i].tile = 0;
            shadow_OAM[i].prop = 0;
            shadow_OAM[i].x = 0;
        }
    }
    disp_oam_n = n;
    /* GBDK's NMI DMA-copies shadow_OAM into OAM each vblank; no explicit call */
}

/* point the demo row at pre-shifted variant disp_scroll (only when emitted) */
static void apply_scroll(const unsigned char *scroll, uint8_t variants) {
    uint8_t c, v;
    if (variants == 0) return;
    v = disp_scroll & 3;
    if (v >= variants) v = 0;
    for (c = 0; c < 32; c++) {
        set_bkg_tile_xy(c, SCROLL_ROW_N, scroll[v * 32 + c]);
    }
}

void nes_disp_init(void) {
    static const unsigned char spal[4] = { 0x11, 0x27, 0x16, 0x0F };
    set_sprite_palette(0, 1, spal);
    SHOW_SPRITES;
    load_scene(gd_title_chr, GD_TITLE_CHR_TILES, gd_title_map,
               gd_title_attr, gd_title_pal);
    load_oam(gd_title_oam, GD_TITLE_OAM_N);
}

void nes_disp_frame(void) {
    static uint8_t last = 0xFF;
    static uint8_t start_prev = 0;
    /* test/demo hook: Start toggles title <-> play (no RAM write needed) */
    uint8_t start_now = (joypad() & J_START) ? 1 : 0;
    if (start_now && !start_prev) disp_scene ^= 1;
    start_prev = start_now;
    if (disp_scene != last) {
        last = disp_scene;
        if (disp_scene == 0) {
            load_scene(gd_title_chr, GD_TITLE_CHR_TILES, gd_title_map,
                       gd_title_attr, gd_title_pal);
            load_oam(gd_title_oam, GD_TITLE_OAM_N);
        } else {
            load_scene(gd_play_chr, GD_PLAY_CHR_TILES, gd_play_map,
                       gd_play_attr, gd_play_pal);
            load_oam(gd_play_oam, GD_PLAY_OAM_N);
        }
    }
    if (disp_scene != 0) {
        apply_scroll(gd_play_scroll, GD_PLAY_SCROLL_VARIANTS);
    }
    disp_flush();
}
