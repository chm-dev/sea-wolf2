
/* probe E: own paced direct-write driver, bank-0 data, unpaused run */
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
    unsigned y, x, i;
    DISPLAY_ON;
    for (y = 0; y < 30; y++)
        for (x = 0; x < 32; x++) probe_map[y * 32 + x] = (unsigned char)((x + y) & 3);
    for (i = 0; i < 240; i++) attrs[i] = 0;
    for (;;) {
        vsync();                      /* writes land in the vblank window */
        blob(0x0000, probe_tiles, 64);
        for (i = 0; i < 960; i += 128) blob(0x2000 + i, probe_map + i, 128);
        blob(0x23C0, attrs, 240);
        blob(0x3F00, palb, 16);
        break;                        /* single burst, then idle */
    }
    for (;;) vsync();
}
