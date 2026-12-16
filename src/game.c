/* Seawolf II NES port - shared game skeleton (Stage 2).
 *
 * Stage 2 boots to the converted title screen and then idles; the gameplay
 * modules are stubs (see game.h).  game_frames is the only shared state and
 * exists so the Mesen smoke test can prove the frame loop runs.
 */
#include "game.h"

volatile unsigned int game_frames = 0;

void game_init(void) {
    /* Stage 3+: reset player/objects/rng/sound state here. */
}

void game_frame(void) {
    /* Stage 3+: input -> update -> collide -> render. */
    game_frames++;
}