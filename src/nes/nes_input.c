/* Seawolf II NES port - NES joypad input (Stage 4, gate G2 provisional D14).
 *
 * Mapping (docs/ATARI_RE_SPEC.md section 5 / PORTING_PLAN D14, marked
 * PROVISIONAL until the user confirms G2):
 *   pad 0 = player 0: A = fire, LEFT/RIGHT = move, START = START,
 *                       SELECT = last-player select, B = OPTION/level
 *   pad 1 = player 1: A = fire, LEFT/RIGHT = move
 * Console keys necessarily live on pad 0 (the original's shared console).
 * Edges are press-edge (previous frame not pressed); the Atari's 3-frame
 * toggle latency / release-wait artefacts are not reproduced (documented in
 * docs/STAGE4_GAMEPLAY.md).
 */
#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../game_logic.h"

static joypads_t pads;
static unsigned char prev0 = 0, prev1 = 0;

void nes_input_init(void)
{
    joypad_init(2, &pads);
}

void game_input_sample(void)
{
    unsigned char p0, p1;
    joypad_ex(&pads);
    p0 = pads.joypads[0];
    p1 = pads.joypads[1];

    game_stick[0].left  = (p0 & J_LEFT)  ? 1 : 0;
    game_stick[0].right = (p0 & J_RIGHT) ? 1 : 0;
    game_stick[0].fire  = (p0 & J_A)     ? 1 : 0;
    game_stick[1].left  = (p1 & J_LEFT)  ? 1 : 0;
    game_stick[1].right = (p1 & J_RIGHT) ? 1 : 0;
    game_stick[1].fire  = (p1 & J_A)     ? 1 : 0;

    game_start_edge  = ((p0 & J_START)  && !(prev0 & J_START))  ? 1 : 0;
    game_select_edge = ((p0 & J_SELECT) && !(prev0 & J_SELECT)) ? 1 : 0;
    game_option_edge = ((p0 & J_B)      && !(prev0 & J_B))      ? 1 : 0;

    prev0 = p0;
    prev1 = p1;
}