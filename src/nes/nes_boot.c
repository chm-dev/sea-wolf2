/* Seawolf II NES port - NES bring-up (Stage 4, updated Stage 5/6).
 *
 * Hands the first screen to the Stage 3 display engine and the per-frame
 * object layer to game_render().  Stage 6: the 2A03 sound driver
 * (nes_sound.c) is brought up here too and stepped once per frame right
 * after the ported state machine (same-frame $3084/$3085/$30B2 parity).
 * No raster kernel: one flat 32 KiB PRG
 * (mapper 30 / UNROM-512, CHR-RAM), per PORTING_PLAN.md gate G0 option A.
 * Stage 5: the NMI is the port's own handler (src/nes/nes_nmi.s, installed
 * at $FFFA by build.ps1); nes_disp_init() streams the title scene through
 * it and leaves PPUMASK on, so no DISPLAY_ON is needed here.
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../config.h"
#include "../game_logic.h"
#include "nes_display.h"
#include "nes_sound.h"

void nes_input_init(void);        /* src/nes/nes_input.c */

void platform_boot(void) {
    DISPLAY_OFF;                  /* GBDK direct-write mode for the init */
    nes_sound_boot();             /* APU up, silent (Stage 6) */
    nes_input_init();
    nes_disp_init();              /* ends with PPUMASK = $1E (display on) */
}

void platform_frame(void) {
    nes_sound_step();             /* after game_frame(): same-frame state */
    game_render();
}