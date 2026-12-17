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
#include "gfx_title_boats.h"
#include "gfx_titlefams.h"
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

/* Sprite tile area 186.. (GFX_LSUB_CLIP_BASE = GFX_LSUB_BASE+GFX_LSUB_MAIN_TILES)
 * is shared by scene: the title scene uploads the title boat/wake families
 * B/C/D there (bank 2, gfx_titlefams.c), the play scene uploads the play
 * sprite left-edge clip variants (tail of gfx_lsub_chr, bank 1).  Every
 * scene switch restores its own half, so neither scene sees stale tiles. */
#define UP_TF_CHR   UP_CHUNK((uint16_t)(GFX_LSUB_CLIP_BASE * 16u), gd_tf_chr, \
                             (uint16_t)(GD_TF_TILES * 16u), 2)
/* src is filled at runtime (upload_scene) - SDCC rejects a constant
 * initializer with banked-array + offset; it starts as gfx_lsub_chr. */
#define UP_PLAY_CLIP UP_CHUNK((uint16_t)(GFX_LSUB_CLIP_BASE * 16u), gfx_lsub_chr, \
                              (uint16_t)(GFX_LSUB_CLIP_TILES * 16u), 1)

/* Scene plans: pattern table, nametable, captured attribute table,
 * palette.  The generated CHR/map/palette tables are bank-1 objects
 * (gfx_display_*.c compiled with -Wf-bo1); the attribute table is fixed. */
const up_chunk_t up_plan_title[] = {
    UP_CHUNK(0x1000, gd_title_chr, (uint16_t)(GD_TITLE_CHR_TILES * 16u), 1),
    UP_CHUNK(0x2000, gd_title_map, 960u, 1),
    UP_CHUNK(0x23C0, gd_title_attr, 64u, 1),
    UP_TF_CHR,
    UP_PAL_TITLE,
};

/* The play pattern table carries the scene tiles plus the runtime HUD glyph
 * tiles directly after them (gd_play_chr ends with the gfx_text glyph set);
 * the HUD indexes the glyphs at GD_PLAY_GT_BASE (nes_hud.c hud_gt_base). */
/* non-const: the clip chunk's source pointer (banked array + tail offset) is
 * set in upload_scene, see the UP_PLAY_CLIP note */
up_chunk_t up_plan_play[] = {
    UP_CHUNK(0x1000, gd_play_chr, (uint16_t)(GD_PLAY_CHR_TILES * 16u), 1),
    UP_CHUNK(0x2000, gd_play_map, 960u, 1),
    UP_CHUNK(0x23C0, gd_play_attr, 64u, 1),
    UP_PLAY_CLIP,
    UP_PAL_PLAY,
};

/* Boot plan: title scene (no glyph tiles - attract streams no text) +
 * sprite graphics/palette (sprite patterns live at $0000, independent of the
 * background base).  Uploaded once - CHR-RAM persists across scene switches.
 * The title attract boats (gfx_title_boats.c, generated by
 * tools/gen_nes_display.py --name title from title_attract f1) are appended
 * to the sprite pattern table right after the game sprite tiles; their
 * 4-byte sprite palette goes to palette slot 2 ($3F18..$3F1B), selected by
 * OAM attribute 0x02 (front priority + palette 2).  The existing play sprite
 * palette upload ($3F14) and play OAM attributes are untouched. */
static const up_chunk_t s_boot_plan[] = {
    UP_CHUNK(0x1000, gd_title_chr, (uint16_t)(GD_TITLE_CHR_TILES * 16u), 1),
    UP_CHUNK(0x2000, gd_title_map, 960u, 1),
    UP_CHUNK(0x23C0, gd_title_attr, 64u, 1),
    UP_CHUNK(0x3F14, gfx_spr_pal, 4u, 0),
    /* sprite palette 0 entries 1..3 ($3F11): shots/bursts white, targets
     * grey (prop 0x00); $3F10 is the backdrop mirror and is not written. */
    UP_CHUNK(0x3F11, gfx_pal0, 3u, 0),
    UP_CHUNK(0x0000, gfx_spr_chr, (uint16_t)(GFX_SPR_TILES * 16u), 0),
    UP_CHUNK((uint16_t)(GFX_SPR_TILES * 16u), gd_tboat_chr,
             (uint16_t)(GD_TBOAT_TILES * 16u), 0),
    UP_CHUNK(0x3F18, gd_tboat_pal, 4u, 0),
    /* moving left player submarine (gfx_lsub_*): 14 tiles right after the
     * title boat/right-sub tiles (GFX_LSUB_BASE), sprite palette 3 at
     * $3F1C = [black, grey, brown]; drawn as OAM sprites in play at the
     * $308D position (2026-12-16 gameplay-fix). */
    /* only the main play sprite art at boot: the left-edge clip variants
     * (tiles 186.., tail of gfx_lsub_chr) are uploaded by the play scene
     * plan, because tiles 186.. carry the title boat/wake families B/C/D
     * in the title scene (UP_TF_CHR). */
    UP_CHUNK((uint16_t)((GFX_SPR_TILES + GD_TBOAT_TILES) * 16u), gfx_lsub_chr,
             (uint16_t)(GFX_LSUB_MAIN_TILES * 16u), 1),
    UP_TF_CHR,
    UP_CHUNK(0x3F1C, gfx_lsub_pal, 4u, 1),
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
        up_plan_play[3].src = gfx_lsub_chr + (GFX_LSUB_MAIN_TILES * 16u);
        upload_begin(up_plan_play, sizeof(up_plan_play) / sizeof(up_plan_play[0]));
    }
}