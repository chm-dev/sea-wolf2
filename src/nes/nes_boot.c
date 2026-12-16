/* Seawolf II NES port - NES bring-up (Stage 3).
 *
 * Hands the first screen and the per-frame display work to the Stage 3
 * display engine (nes_display.c), which uploads the generated title/play
 * scene data and streams the moving-row / OAM updates.  No raster kernel, no
 * bank switching: one flat 32 KiB PRG (mapper 30 / UNROM-512, CHR-RAM), per
 * PORTING_PLAN.md gate G0 option A.
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "nes_display.h"

void platform_boot(void) {
    DISPLAY_OFF;
    nes_disp_init();
    DISPLAY_ON;
}

void platform_frame(void) {
    nes_disp_frame();
}