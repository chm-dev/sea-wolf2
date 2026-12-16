/* Seawolf II NES port - NES bring-up (Stage 4).
 *
 * Hands the first screen to the Stage 3 display engine and the per-frame
 * object layer to game_render().  No raster kernel, no bank switching: one
 * flat 32 KiB PRG (mapper 30 / UNROM-512, CHR-RAM), per PORTING_PLAN.md gate
 * G0 option A.  The NMI stays GBDK's OAM-DMA path (short, per AGENTS.md).
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "../game_logic.h"
#include "nes_display.h"

void nes_input_init(void);        /* src/nes/nes_input.c */

void platform_boot(void) {
    DISPLAY_OFF;
    nes_input_init();
    nes_disp_init();
    DISPLAY_ON;
}

void platform_frame(void) {
    game_render();
}