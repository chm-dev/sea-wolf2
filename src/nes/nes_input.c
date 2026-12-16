/* Seawolf II NES port - NES input stub (Stage 2).
 *
 * The controller mapping is open gate G2 (docs/ATARI_RE_SPEC.md / HANDOFF):
 * the Atari joystick/paddle readings are not yet mapped to NES joypads.
 * Stage 2 therefore has no input; this file only documents the intended
 * interface so Stage 4 has a place to land it.
 *
 * Intended interface (Stage 4):
 *   void nes_input_init(void);            joypad_init(1, &joypads)
 *   uint8_t nes_input_poll(void);         refresh joypads, return button mask
 */
#include "../platform.h"

/* Returns 0: no buttons.  Kept out of the frame loop until Stage 4 wires it. */
uint8_t nes_input_poll(void) {
    return 0;
}