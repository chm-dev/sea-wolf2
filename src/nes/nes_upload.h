/* Seawolf II NES port - Stage 5: own NMI PPU upload path (NES-only).
 *
 * Stage 4 pushed scene data through GBDK's VRAM transfer queue
 * (set_bkg_data/set_bkg_tiles), whose buffer lives at $0100-$01FF - the
 * same page the 6502 hardware stack grows down into - and whose drain
 * behaviour proved unreliable for mixed burst/small writes (see
 * docs/STAGE5_FIX_NOTES.md).  Stage 5 replaces it with:
 *
 *   - a static upload plan per scene (chunk = {PPU addr, len, src ptr,
 *     bank}), drained by our own NMI handler (src/nes/nes_nmi.s) across
 *     vblanks within a fixed per-vblank byte budget;
 *   - a dirty-tile queue for the HUD text rows, drained a few tiles per
 *     vblank by the same NMI (src/nes/nes_hud.c);
 *   - GBDK's palette shadow ($0320-$0338) kept as the single source of
 *     truth: the NMI uploads it to $3F00-$3F1F byte-for-byte like GBDK's
 *     own NMI did, so set_bkg_palette/set_sprite_palette behave exactly
 *     as in Stage 3/4.
 *
 * The NMI never touches $0100-$01FF.  OAM DMA (shadow page $02) stays in
 * the NMI, gated by oam_dirty.
 */
#ifndef NES_UPLOAD_H
#define NES_UPLOAD_H

#include <stdint.h>

/* Chunk descriptor.  Layout is read by the NMI asm (nes_nmi.s) - keep in
 * sync (SDCC/mos6502 structs are packed, no padding): the members occupy
 * [0]=ppu_lo [1]=ppu_hi [2]=src_lo [3]=src_hi [4]=len_lo [5]=len_hi
 * [6]=bank (0 = fixed bank, 1 = switchable bank mapped at $8000). */
typedef struct {
    uint16_t ppu;                    /* PPUADDR target                */
    const unsigned char *src;        /* source bytes (runtime window) */
    uint16_t len;
    uint8_t bank;
} up_chunk_t;

/* Engine state (nes_upload.c).  up_active/up_done/up_* are written by the
 * NMI asm while a plan drains; main code only writes them via upload_*()
 * when no plan is active. */
extern uint8_t  up_active;          /* 1 while a plan is draining          */
extern uint8_t  up_done;            /* 1 once the active plan finished     */
extern uint8_t  up_plan_idx;        /* current chunk index                 */
extern uint16_t up_off;             /* offset into the current chunk       */
extern uint16_t up_ppu;             /* next PPU address of the chunk       */
extern uint8_t  up_bank;            /* bank currently mapped at $8000      */
extern const up_chunk_t *up_plan;   /* pointer to the chunk array          */
extern uint8_t  up_nchunks;
extern uint8_t  oam_dirty;          /* 1 -> NMI DMAs shadow_OAM            */
extern uint8_t  up_budget;          /* PPU bytes to upload per vblank      */
extern uint16_t up_vblanks;         /* vblanks spent draining (measured)   */

#define UP_BUDGET_DEF 144           /* see docs/STAGE5_FIX_NOTES.md        */

/* Scene plans (nes_upload.c): CHR + nametable + captured attribute table. */
extern const up_chunk_t up_plan_title[];
extern up_chunk_t up_plan_play[];   /* non-const: clip src set at play upload */

void upload_boot(void);                       /* title scene + glyph CHR    */
void upload_scene(uint8_t scene);             /* 0=title 1=play, palettes  */
void upload_begin(const up_chunk_t *plan, uint8_t nchunks);

#endif /* NES_UPLOAD_H */