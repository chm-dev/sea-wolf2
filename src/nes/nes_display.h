/* Seawolf II NES port - Stage 3/4 display engine API (NES-only).
 *
 * Scene uploader (generated gfx_display_* tables) + the Stage 4 object layer:
 * shadow-OAM sprites and per-slot target x bookkeeping driven by the ported
 * Atari-layout state (sw_st/sw_os).  game_render() (declared in game_logic.h)
 * is the per-frame hook; nes_disp_init() is the boot-time upload.
 */
#ifndef NES_DISPLAY_H
#define NES_DISPLAY_H

#include <stdint.h>

extern uint8_t disp_scene;    /* 0 = title/attract, 1 = play (mode-driven)  */
extern uint16_t disp_tiles;   /* tiles uploaded last (budget check)         */
extern uint8_t disp_oam_n;    /* OAM entries written last                   */

void nes_disp_init(void);

#endif /* NES_DISPLAY_H */