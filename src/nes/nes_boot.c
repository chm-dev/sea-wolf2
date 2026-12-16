/* Seawolf II NES port - NES bring-up (Stage 4, updated Stage 5).
 *
 * Hands the first screen to the Stage 3 display engine and the per-frame
 * object layer to game_render().  No raster kernel: one flat 32 KiB PRG
 * (mapper 30 / UNROM-512, CHR-RAM), per PORTING_PLAN.md gate G0 option A.
 * Stage 5: the NMI is the port's own handler (src/nes/nes_nmi.s, installed
 * at $FFFA by build.ps1); nes_disp_init() streams the title scene through
 * it and leaves PPUMASK on, so no DISPLAY_ON is needed here.
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "../game_logic.h"
#include "nes_display.h"

void nes_input_init(void);        /* src/nes/nes_input.c */

void platform_boot(void) {
    DISPLAY_OFF;                  /* GBDK direct-write mode for the init */
    nes_input_init();
    nes_disp_init();              /* ends with PPUMASK = $1E (display on) */
}

void platform_frame(void) {
    game_render();
}