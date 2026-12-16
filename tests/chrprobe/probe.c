/* CHR upload probe (Stage 5 diagnostic, not shipped): minimal GBDK NES program
 * that uploads a known tile pattern + nametable and leaves it on screen.
 * Variant selected by -DPROBE_BANK1 (data in switchable bank via SWITCH_ROM)
 * and -DPROBE_TILES=n (tile count).  Screenshot tells us whether the GBDK
 * upload path + Mesen show what the source arrays contain. */
#include <nes/nes.h>

#if PROBE_BANK1
#define BANKED __attribute__((section("BANK1")))
#else
#define BANKED
#endif

/* 4 tiles: 0 blank, 1 solid, 2 checker-ish, 3 diagonal */
static const unsigned char tiles[64] BANKED = {
    0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00, 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,
    0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF, 0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,0xFF,
    0xAA,0x55,0xAA,0x55,0xAA,0x55,0xAA,0x55, 0x55,0xAA,0x55,0xAA,0x55,0xAA,0x55,0xAA,
    0x81,0x42,0x24,0x18,0x18,0x24,0x42,0x81, 0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,
};
static const unsigned char map[32*30] BANKED = { 0 };

void main(void) {
    unsigned i;
    for (i = 0; i < 32*30; i++) map[i] = (unsigned char)(i % 4);
    DISPLAY_OFF;
#if PROBE_BANK1
    SWITCH_ROM(1);
    set_bkg_data(0, 4, tiles);
    set_bkg_tiles(0, 0, 32, 30, map);
    set_bkg_palette(0, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
    set_bkg_palette(1, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
    set_bkg_palette(2, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
    set_bkg_palette(3, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
    SWITCH_ROM(0);
#else
    set_bkg_data(0, 4, tiles);
    set_bkg_tiles(0, 0, 32, 30, map);
    set_bkg_palette(0, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
    set_bkg_palette(1, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
    set_bkg_palette(2, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
    set_bkg_palette(3, 1, (const palette_color_t[]){ 0x22, 0x17, 0x16, 0x27 });
#endif
    DISPLAY_ON;
    while (1) { vsync(); }
}