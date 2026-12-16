/* CHR upload probe main (Stage 5 diagnostic, not shipped). */
#include <nes/nes.h>

extern const unsigned char probe_tiles[64];
extern unsigned char probe_map[960];

static const palette_color_t pal[16] = {
    0x22, 0x17, 0x16, 0x27,  0x22, 0x17, 0x16, 0x27,
    0x22, 0x17, 0x16, 0x27,  0x22, 0x17, 0x16, 0x27 };

void main(void) {
    DISPLAY_ON;
    unsigned i;
#ifdef PROBE_BANK1
    SWITCH_ROM(1);
    for (i = 0; i < 960; i++) probe_map[i] = (unsigned char)(i & 3);
    set_bkg_data(0, 4, probe_tiles);
    set_bkg_tiles(0, 0, 32, 30, probe_map);
    SWITCH_ROM(0);
#else
    for (i = 0; i < 960; i++) probe_map[i] = (unsigned char)(i & 3);
    set_bkg_data(0, 4, probe_tiles);
    set_bkg_tiles(0, 0, 32, 30, probe_map);
#endif
    set_bkg_palette(0, 4, pal);
    {   /* post-burst single-tile updates: do 1-byte queue entries land? */
        unsigned char one0 = 3, one1 = 2;
        set_bkg_tiles(0, 0, 1, 1, &one0);
        set_bkg_tiles(31, 29, 1, 1, &one1);
    }
    while (1) { vsync(); }
}