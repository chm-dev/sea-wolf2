#ifndef GFX_DISPLAY_PLAYOBJ_H
#define GFX_DISPLAY_PLAYOBJ_H

/* Play object pass (hand-written, bank 1: gfx_display_playobj.c).
 * The state lives in nes_display.c (fixed-bank RAM); playobj_frame()
 * must be called with bank 1 mapped (SWITCH_ROM(1)).
 * Round 3: the target box-x tracker, the wave-row k tracker and the
 * destroyed-mine mask moved to the shared logic (src/objects.c:
 * gs_ship_xb, gs_wave_k, gs_wave_dead) so collisions and display use the
 * same geometry; the display-side state below is only for incremental
 * redraw bookkeeping. */
#include <stdint.h>

extern uint8_t  po_ship_art_drawn[3];
extern int16_t  po_ship_x0[3];
extern uint8_t  po_shot_shown;
extern uint8_t  po_sub_px_drawn[2];
extern uint8_t  po_cloud_drawn[4];
extern uint8_t  po_cloud_valid;
extern uint8_t  po_trk_ok;

void playobj_frame(void);

#endif
