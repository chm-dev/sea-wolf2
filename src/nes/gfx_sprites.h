#ifndef GFX_SPRITES_H
#define GFX_SPRITES_H
#define GFX_SPR_TILES 15   /* legacy sprite slots before the title tiles */
extern const unsigned char gfx_spr_chr[];
extern const unsigned char gfx_spr_pal[4];
extern const unsigned char gfx_pal0[3];
#define GFX_SPR_PAL0 0x00
#define GFX_SPR_PAL1 0x01
#define GFX_SPR_PAL2 0x02
#define GFX_SPR_PAL3 0x03
#include "gfx_display_lsub.h"   /* bank-1 play sprite art + tables */
#endif
