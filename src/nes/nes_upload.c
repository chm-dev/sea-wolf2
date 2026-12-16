/* Seawolf II NES port - Stage 5 upload engine (NES-only).
 *
 * Static scene upload plans + the plan state the NMI drains.  See
 * nes_upload.h for the design; the drain itself lives in nes_nmi.s.
 *
 * Source pointers: the generated scene tables (the gd_title_* and
 * gd_play_* arrays) live in the switchable bank; SDCC/mos6502 16-bit
 * pointer values for bank-1 symbols are the $8000-window runtime
 * addresses (the linker-space $18000+ values truncate), which is exactly
 * what the NMI needs once it maps bank 1 - the same convention
 * nes_display.c already relies on.
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "nes_upload.h"
#include "gfx_display_title.h"
#include "gfx_display_play.h"
#include "gfx_sprites.h"
#include "gfx_text.h"

/* Attribute tables are generated per scene (gfx_display_*.c, 64-byte hardware
 * layout: 8x8 blocks of 32x32 px, four 2-bit fields per 16x16 quadrant -
 * nesdev wiki "PPU attribute tables").  The old shared gfx_attr_hw.c capture
 * (uniform 0x55) predated per-cell palettes and scrambled every tile colour. */

uint8_t up_active = 0;
uint8_t up_done = 0;
uint8_t up_plan_idx = 0;
uint16_t up_off = 0;
uint16_t up_ppu = 0;
uint8_t up_bank = 0;
const up_chunk_t *up_plan = 0;
uint8_t up_nchunks = 0;
uint8_t oam_dirty = 0;
uint8_t up_budget = UP_BUDGET_DEF;
uint16_t up_vblanks = 0;

#define UP_CHUNK(ppu_addr, src_ptr, chunk_len, chunk_bank) {                  \
        (uint16_t)(ppu_addr), (const unsigned char *)(src_ptr),               \
        (uint16_t)(chunk_len), (chunk_bank) }

/* Pattern-table bases: PPUCTRL bit 4 (PPUCTRL_BG_CHR) is set by
 * nes_disp_init(), so background patterns start at CHR $1000 and sprite
 * patterns at $0000 (PPUCTRL bit 3 clear).  Background tiles are therefore
 * laid out as: scene art at $1000 (tiles 0..199), HUD glyphs at $1C80
 * (tiles 200..247, GT_BASE=200).  Palettes: $3F04..$3F1F background,
 * $3F14.. sprite palette 0 - all pushed as plain plan chunks (GBDK's
 * set_bkg_palette/set_sprite_* funnel through its VRAM transfer queue,
 * which our own NMI never drains - observed 2026-12-16, gray screen).
 * NOTE: the palette tables live in the banked gfx_display_* files, so their
 * chunks carry bank 1 like the CHR/map chunks (2026-12-16 bug: bank 0 made
 * the NMI read fixed-bank bytes at the $8000-window address -> the whole
 * background palette came out wrong and the screen rendered monochrome). */
/* $3F00-$3F0F = palette slots 0-3 (slot 0 carries the backdrop at $3F00):
 * the attribute table indexes these directly, so the whole 16-byte table
 * goes to $3F00, not $3F04 (2026-12-16 bug fix: slot 0 was never written and
 * cells using palette 0 read power-on garbage). */
#define UP_PAL_TITLE  UP_CHUNK(0x3F00, gd_title_pal, 16u, 1)
#define UP_PAL_PLAY   UP_CHUNK(0x3F00, gd_play_pal, 16u, 1)

/* Scene plans: pattern table, nametable, captured attribute table,
 * palette.  The generated CHR/map/palette tables are bank-1 objects
 * (gfx_display_*.c compiled with -Wf-bo1); the attribute table is fixed. */
const up_chunk_t up_plan_title[] = {
    UP_CHUNK(0x1000, gd_title_chr, (uint16_t)(GD_TITLE_CHR_TILES * 16u), 1),
    UP_CHUNK(0x2000, gd_title_map, 960u, 1),
    UP_CHUNK(0x23C0, gd_title_attr, 64u, 1),
    UP_PAL_TITLE,
};

/* The play pattern table carries the scene tiles plus the runtime HUD glyph
 * tiles directly after them (gd_play_chr ends with the gfx_text glyph set);
 * the HUD indexes the glyphs at GD_PLAY_GT_BASE (nes_hud.c hud_gt_base). */
const up_chunk_t up_plan_play[] = {
    UP_CHUNK(0x1000, gd_play_chr, (uint16_t)(GD_PLAY_CHR_TILES * 16u), 1),
    UP_CHUNK(0x2000, gd_play_map, 960u, 1),
    UP_CHUNK(0x23C0, gd_play_attr, 64u, 1),
    UP_PAL_PLAY,
};

/* Boot plan: title scene (no glyph tiles - attract streams no text) +
 * sprite graphics/palette (sprite patterns live at $0000, independent of the
 * background base).  Uploaded once - CHR-RAM persists across scene switches. */
static const up_chunk_t s_boot_plan[] = {
    UP_CHUNK(0x1000, gd_title_chr, (uint16_t)(GD_TITLE_CHR_TILES * 16u), 1),
    UP_CHUNK(0x2000, gd_title_map, 960u, 1),
    UP_CHUNK(0x23C0, gd_title_attr, 64u, 1),
    UP_CHUNK(0x3F14, gfx_spr_pal, 4u, 0),
    UP_CHUNK(0x0000, gfx_spr_chr, (uint16_t)(GFX_SPR_TILES * 16u), 0),
    UP_PAL_TITLE,
};

void upload_begin(const up_chunk_t *plan, uint8_t nchunks) {
    up_plan = plan;
    up_nchunks = nchunks;
    up_plan_idx = 0;
    up_off = 0;
    up_done = 0;
    up_active = 1;               /* last: the NMI only reads it when set */
}

void upload_boot(void) {
    upload_begin(s_boot_plan, sizeof(s_boot_plan) / sizeof(s_boot_plan[0]));
}

void upload_scene(uint8_t scene) {
    if (scene == 0) {
        upload_begin(up_plan_title, sizeof(up_plan_title) / sizeof(up_plan_title[0]));
    } else {
        upload_begin(up_plan_play, sizeof(up_plan_play) / sizeof(up_plan_play[0]));
    }
}