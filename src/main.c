/* Seawolf II NES port - shared entry point and frame loop.
 *
 * Platform-specific bring-up lives in platform_boot() (src/nes/ for NES);
 * everything here is shared.  The loop waits on vblank (vsync()) so game
 * logic runs at the display rate, matching the Atari's frame-locked game.
 */
#include "game.h"
#include "platform.h"
#include "config.h"

void main(void) {
    platform_boot();
    game_init();

    DISPLAY_ON;
    SHOW_BKG;

    for (;;) {
        vsync();
        game_frame();
        platform_frame();
    }
}