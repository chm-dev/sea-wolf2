
/* probe D: direct PPUDATA writes chunked one-per-frame; no GBDK queue at all */
#include <nes/nes.h>
extern const unsigned char probe_tiles[];
extern unsigned char probe_map[];
static const unsigned char palb[16] = {
    0x22,0x17,0x16,0x27,  0x0F,0x30,0x16,0x27,
    0x22,0x17,0x16,0x27,  0x0F,0x30,0x16,0x27 };
static unsigned char attrs[240];
static void blob(unsigned addr, const unsigned char *d, unsigned n)
{
    PPUADDR = (unsigned char)(addr >> 8);
    PPUADDR = (unsigned char)(addr & 0xFF);
    while (n--) PPUDATA = *d++;
}
void main(void)
{
    unsigned y, x, i, stage = 0;
    DISPLAY_ON;
    for (y = 0; y < 30; y++)
        for (x = 0; x < 32; x++) probe_map[y * 32 + x] = (unsigned char)((x + y) & 3);
    for (i = 0; i < 240; i++) attrs[i] = 0;
    i = 0;
    /* D1: all stages up-front, no vsync pacing */
    for (;;) {
        switch (stage) {
        case 0: blob(0x0000, probe_tiles, 64); stage = 1; break;
        case 1:
            blob(0x2000 + i, probe_map + i, 128);
            i += 128;
            if (i >= 960) { stage = 2; i = 0; }
            break;
        case 2:
            blob(0x23C0 + i, attrs + i, 128);
            i += 128;
            if (i >= 240) { stage = 3; }
            break;
        case 3: blob(0x3F00, palb, 16); stage = 4; break;
        default: break;
        }
    }
}
