#ifndef GFX_DISPLAY_COLLIDE_H
#define GFX_DISPLAY_COLLIDE_H

/* GTIA P/M-vs-playfield latch predictor (hand-written, bank 1:
 * gfx_display_collide.c).  Fills sw_st[$3095-$309C] from the current state
 * (which is the previously displayed frame).  Called through the platform
 * hook game_latch_compute(): the NES hook switches bank 1 around it and
 * skips only the frames on which the upload NMI could finish its plan and
 * restore bank 0. */
void po_collide_latch(void);

#endif
