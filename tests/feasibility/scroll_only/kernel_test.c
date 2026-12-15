/* Seawolf II NES port - Stage 0 feasibility spike.
 *
 * Screen: 32x27 BG cells (256x216) at NES y=8..223 (vscroll 232 -> NT row 0
 * at screen line 8), placeholder nametable art with clearly distinct rows and
 * mode-2-like text rows so horizontal scroll and band changes are visible.
 * 4 BG palettes + 4 sprite palettes (GBDK sprite palette 0-3 = $3F11/15/19/1D).
 * 8 sprites: #0 = stationary sprite-0 hit marker (top row opaque, line 79),
 * #1-4 player-like, #5-7 missile-like; the 7 move slightly every frame.
 * OAM upload: GBDK runtime - shadow_OAM[] is DMA'd to $4014 by the GBDK NMI
 * every vblank (recorded for the report).
 * Timed raster kernel (kernel.s): sprite-0 hit + cycle-counted per-line
 * fine-X / backdrop writes at the Seawolf II event lines.
 * Probe hooks: mark_a/mark_b (frame markers), spike_frame, _k_hit/_k_done.
 */
#include <nes/nes.h>
#include <stdint.h>

extern void spike_kernel(void);

volatile uint8_t spike_frame;
volatile uint8_t spike_mode = 1;

void mark_a(void) { }
void mark_b(void) { }

/* GBDK 2bpp: 16 bytes/tile, rows of (lo, hi), bit 7 = leftmost pixel. */
static const uint8_t bg_tiles[8 * 16] = {
    /* 0: blank */
    0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00,
    /* 1: vertical lines 8px (colour 1) */
    0x81,0x00, 0x81,0x00, 0x81,0x00, 0x81,0x00, 0x81,0x00, 0x81,0x00, 0x81,0x00, 0x81,0x00,
    /* 2: horizontal bands (colour 2 top half, transparent bottom half) */
    0x00,0x01, 0x00,0x01, 0x00,0x01, 0x00,0x01, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00,
    /* 3: checkerboard (colour 3) */
    0xF0,0x01, 0x0F,0x01, 0xF0,0x01, 0x0F,0x01, 0xF0,0x01, 0x0F,0x01, 0xF0,0x01, 0x0F,0x01,
    /* 4: half checker (colour 1, top half) - text row glyph */
    0xF0,0x00, 0x0F,0x00, 0xF0,0x00, 0x0F,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00,
    /* 5: diagonal (colour 1) - text row glyph */
    0x80,0x00, 0x40,0x00, 0x20,0x00, 0x10,0x00, 0x08,0x00, 0x04,0x00, 0x02,0x00, 0x01,0x00,
    /* 6: vertical lines 4px-ish (colour 1, bits 0/3/4/7) */
    0x99,0x00, 0x99,0x00, 0x99,0x00, 0x99,0x00, 0x99,0x00, 0x99,0x00, 0x99,0x00, 0x99,0x00,
    /* 7: solid (colour 3) */
    0xFF,0x01, 0xFF,0x01, 0xFF,0x01, 0xFF,0x01, 0xFF,0x01, 0xFF,0x01, 0xFF,0x01, 0xFF,0x01,
};

static const uint8_t spr_tiles[4 * 16] = {
    /* 0: sprite-0 hit marker: only the top row opaque (colour 1) */
    0xFF,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00,
    /* 1: player-like ship A */
    0x3C,0x00, 0x7E,0x00, 0xE7,0x00, 0xFF,0x00, 0xBD,0x00, 0x66,0x00, 0x24,0x00, 0x00,0x00,
    /* 2: player-like diamond B */
    0x18,0x00, 0x3C,0x00, 0x7E,0x00, 0xFF,0x00, 0x7E,0x00, 0x3C,0x00, 0x18,0x00, 0x00,0x00,
    /* 3: missile (2x2 dot) */
    0x00,0x00, 0x00,0x00, 0x00,0x00, 0x18,0x00, 0x18,0x00, 0x00,0x00, 0x00,0x00, 0x00,0x00,
};

static const palette_color_t pal[4 * 4] = {
    0x0F, 0x16, 0x2A, 0x30,   /* BG/OBJ 0: bands + backdrop 0x0F */
    0x0F, 0x21, 0x18, 0x10,   /* 1 */
    0x0F, 0x27, 0x36, 0x11,   /* 2 */
    0x0F, 0x1C, 0x31, 0x14,   /* 3 */
};

static uint8_t map_row[32];
static uint8_t sp_x[7], sp_y[7], sp_dx[7], sp_dy[7];
static const uint8_t sp_tile[7] = { 1, 2, 1, 2, 3, 3, 3 };
static const uint8_t sp_prop[7] = { 1, 1, 1, 1, 2, 2, 2 };
static const uint8_t sp_bx[7]   = { 40, 100, 160, 220, 70, 130, 190 };
static const uint8_t sp_by[7]   = { 60, 100, 140, 180, 80, 120, 160 };

void main(void) {
    uint8_t r, c, i;
    DISPLAY_OFF;
    set_bkg_palette(0, 4, pal);
    set_sprite_palette(0, 4, pal);
    set_bkg_data(0, 8, bg_tiles);
    set_sprite_data(0, 4, spr_tiles);

    /* nametable: 27 content rows + 3 blank border rows (screen y 8..223) */
    static const uint8_t rt[27] = {
        6,6, 1,1, 2,2, 3,3, 6,6, 1,1, 0,0, 3,3, 0,0, 6,6, 1,1, 2,2, 7,7,7
    };
    for (r = 0; r < 30; r++) {
        if (r >= 27) {
            for (c = 0; c < 32; c++) map_row[c] = 0;
        } else if (r == 12 || r == 13 || r == 16 || r == 17) {
            /* mode-2-like text rows: cycle 4 glyph-like tiles */
            for (c = 0; c < 32; c++)
                map_row[c] = 4 + ((c + ((r == 13 || r == 17) ? 2 : 0)) & 3);
        } else {
            for (c = 0; c < 32; c++) map_row[c] = rt[r];
        }
        set_bkg_tiles(0, r, 32, 1, map_row);
    }
    /* attributes: 16x16 blocks, palette per band (block rows 0-13) */
    for (r = 0; r < 14; r++) {
        uint8_t p = r < 4 ? 0 : r < 8 ? 1 : r < 12 ? 2 : 3;
        for (c = 0; c < 16; c++) set_bkg_attribute_xy_nes16x16(c, r, p);
    }

    /* sprite 0: stationary hit marker, top row on line 79 (OAM y = screen - 1) */
    set_sprite_tile(0, 0);
    set_sprite_prop(0, 0);
    move_sprite(0, 16, 78);
    for (i = 0; i < 7; i++) {
        sp_x[i] = sp_bx[i];
        sp_y[i] = sp_by[i];
        sp_dx[i] = (i & 1) ? 255 : 1;    /* -1 / +1 */
        sp_dy[i] = (i & 2) ? 254 : 1;    /* -2 / +1 */
        set_sprite_tile(i + 1, sp_tile[i]);
        set_sprite_prop(i + 1, sp_prop[i]);
        move_sprite(i + 1, sp_x[i], sp_y[i]);
    }

    move_bkg(0, 232);                    /* NT row 0 at screen line 8 */
    SHOW_BKG;
    SHOW_SPRITES;
    DISPLAY_ON;

    while (1) {
        vsync();
        mark_a();
        for (i = 0; i < 7; i++) {
            sp_x[i] += sp_dx[i];
            if (sp_x[i] > sp_bx[i] + 3 || sp_x[i] < sp_bx[i] - 3) sp_dx[i] = -sp_dx[i];
            sp_y[i] += sp_dy[i];
            if (sp_y[i] > sp_by[i] + 2 || sp_y[i] < sp_by[i] - 2) sp_dy[i] = -sp_dy[i];
            move_sprite(i + 1, sp_x[i], sp_y[i]);
        }
        if (spike_mode == 1) spike_kernel();
        mark_b();
        spike_frame++;
    }
}