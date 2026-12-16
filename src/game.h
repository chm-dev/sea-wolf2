/* Seawolf II NES port - shared game skeleton (Stage 2).
 *
 * Stage 2 only boots to the converted title screen.  The modules below are
 * deliberate no-op stubs with the interfaces Stage 3+ will fill in (see
 * PORTING_PLAN.md section 4 and docs/STAGE2_BUILD.md):
 *   display  - title screen upload lives in src/nes/nes_boot.c for now
 *   input    - src/nes/nes_input.c stub (input mapping is gate G2, open)
 *   player / objects / collision / rng / sound / data - not started
 */
#ifndef SEAWOLF_GAME_H
#define SEAWOLF_GAME_H

/* NB (2026-12-16): no <stdint.h> here.  Under the bundled GBDK's sdcpp, a
 * header that included <stdint.h> had its declarations silently dropped from
 * the preprocessed output (main.c then got implicit declarations, sdcc
 * warnings 112/84).  unsigned int is 16-bit on both targets. */
#include "platform.h"

/* Frames rendered since boot; the smoke test reads it to prove the frame
 * loop (and the vblank path) is running. */
extern volatile unsigned int game_frames;

void game_init(void);
void game_frame(void);

#endif /* SEAWOLF_GAME_H */
