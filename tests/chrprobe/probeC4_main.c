/* CHR upload probe main (Stage 5 diagnostic, not shipped). */
#include <nes/nes.h>

extern const unsigned char probe_tiles[64];
extern unsigned char probe_map[960];

static const palette_color_t pal[16] = {
    0x22, 0x17, 0x16, 0x27,  0x22, 0x17, 0x16, 0x27,
    0x22, 0x17, 0x16, 0x27,  0x22, 0x17, 0x16, 0x27 };


/* stack-depth hog: recursive chain ~1.5 KiB, called around the uploads */
static unsigned char deep(unsigned n)
{
    unsigned char buf[16];
    buf[0] = (unsigned char)n;
    if (n > 0) return (unsigned char)(deep(n - 1) + buf[0]);
    return 1;
}

void main(void) {
    deep(20);
    DISPLAY_ON;
    unsigned i;
#ifdef PROBE_BANK1
    SWITCH_ROM(1);
    for (i = 0; i < 960; i++) probe_map[i] = (unsigned char)(i & 3);
    deep(20);
    set_bkg_data(0, 4, probe_tiles);
    deep(20);
    set_bkg_tiles(0, 0, 32, 30, probe_map);
    SWITCH_ROM(0);
#else
    for (i = 0; i < 960; i++) probe_map[i] = (unsigned char)(i & 3);
    deep(20);
    set_bkg_data(0, 4, probe_tiles);
    deep(20);
    set_bkg_tiles(0, 0, 32, 30, probe_map);
#endif
    set_bkg_palette(0, 4, pal);
    while (1) { vsync(); }
}