/* Seawolf II NES port - Stage 3 display engine API (NES-only).
 *
 * Uploader/streamer for the generated scene data (gfx_display_*.c) plus the
 * G0-option-A moving-row mechanism and the shadow-OAM PMG set.  The test
 * harness drives it by writing disp_scene / disp_scroll in RAM.
 */
#ifndef NES_DISPLAY_H
#define NES_DISPLAY_H

#include <stdint.h>

extern uint8_t disp_scene;    /* 0 = title, 1 = play (test-writable) */
extern uint8_t disp_scroll;   /* fine HSCROL 0..3 for the demo row */
extern uint8_t disp_tiles;    /* tiles uploaded last (budget check) */
extern uint8_t disp_oam_n;    /* OAM entries written last */

void nes_disp_init(void);
void nes_disp_frame(void);

#endif /* NES_DISPLAY_H */