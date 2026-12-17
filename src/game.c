/* Seawolf II NES port - frame orchestration (the deferred-VBI equivalent).
 *
 * Stage 4.  One frame = one update of the ported simulation, in the Atari's
 * deferred-VBI order (docs/atari_models.md 4b section 9 / 4c section 4 /
 * 4d section 2):
 *
 *   timeout countdown (every frame, even on early-exit frames)
 *   START edge        -> INIT_GAME and no simulation this frame
 *   SELECT/OPTION     -> $04C7 / $04CE toggles (immediate edges, G2/D14)
 *   full simulation:  banner tick -> shadow copy -> target move ->
 *                     cadence gate/presentation -> spawn -> collision scan
 *                     -> explosion blit -> explosion timers -> player move
 *                     -> fire -> decay -> SFX counters -> boat drift ->
 *                     sound presence -> timer block -> round-end check ->
 *                     results phase
 *
 * The NMI stays short (GBDK OAM DMA only); all of the above runs in the
 * main loop after vsync(), i.e. the per-frame update the plan's item 1 asks
 * for.  Rendering is a platform hook (game_render).
 */
#include "game_logic.h"

volatile unsigned int game_frames = 0;
static unsigned char frame14 = 0;          /* the port's $14 (4a section 3) */

game_stick_t game_stick[2];
unsigned char game_start_edge = 0;
unsigned char game_select_edge = 0;
unsigned char game_option_edge = 0;

/* attract timeout $04CC/$04CD: 16-bit countdown with the low-byte-first
 * borrow rule ($099D-$09AD), running on every frame. */
static void tout_countdown(void)
{
    unsigned char lo = sw_os[OS_TOUT_LO];
    unsigned char hi = sw_os[OS_TOUT_LO + 1];
    if (lo == 0 && hi == 0) return;
    if (lo != 0) {
        lo--;
    } else {
        hi--;
        lo = 0xFF;
    }
    sw_os[OS_TOUT_LO] = lo;
    sw_os[OS_TOUT_LO + 1] = hi;
}

static void shadow_update(void)
{
    unsigned char s;
    for (s = 0; s < 8; s++)                 /* $0A8C block */
        sw_st[ST_SHADOW + s] = sw_st[ST_LIFE + s];
}

void game_init(void)
{
    game_frames = 0;
    frame14 = 0;
    rng_seed(0x5EEDUL);
    gs_init_attract();                      /* boot state: attract, $8F00 */
    sw_st[ST_INITFLAG] = 1;
}

void game_frame(void)
{
    unsigned char hi;

    game_input_sample();
    game_frames++;
    frame14++;

    tout_countdown();                       /* $099D - runs on every frame */

    if (game_start_edge) {
        /* $09D6 early exit + foreground INIT_GAME in the same frame: the
         * frame ends post-init with no simulation (4d section 2/3). */
        gs_init_game();
        rng_seed(0x5EEDUL);                 /* one fixed sequence per round */
        sw_st[ST_INITFLAG] = 1;
        return;
    }
    if (game_select_edge) sw_os[OS_PLAYER] ^= 1;    /* $0821 */
    if (game_option_edge) sw_os[OS_LEVEL]  ^= 1;    /* $0842 */

    /* attract-timeout window: high byte $01-$7F -> re-init ($07A8-$07B7) */
    hi = sw_os[OS_TOUT_LO + 1];
    if (hi >= 0x01 && hi <= 0x7F) {
        gs_init_attract();
        sw_st[ST_INITFLAG] = 1;
    }

    /* ---- the deferred VBI body ---- */
    /* round 3: GTIA latch for the PREVIOUS displayed frame ($09B8 copies
     * $D000-$D007 before anything else).  The playfield picture exists only
     * in play mode; in attract the display is the title scene and no shot or
     * target may be acted on, so the latch is zeroed there. */
    if (sw_os[OS_MODE] == 0) {
        game_latch_compute();                            /* gtia $D000-$D007 copy */
    } else {
        unsigned char li;
        for (li = 0; li < 8u; li++) sw_st[ST_LATCH + li] = 0;
    }
    ob_banner_tick();                                    /* $0A0C */
    shadow_update();                                    /* $0A8C */
    ob_move();                                          /* $0AD7 */
    ob_presentation(frame14, sw_os[OS_MODE], sw_os[OS_LEVEL]);  /* $0B19 */
    ob_spawn(sw_os[OS_MODE], sw_st[ST_TIMER]);          /* $0C00 */
    ob_collision_scan();                                /* $0CC7 */
    ob_records_blit();                                  /* $0D7E */
    ob_explosion_timers();                              /* $0DC6 */
    ob_players_move();                                  /* $0DFD */
    ob_fire();                                          /* $0E40 */
    ob_decay(sw_os[OS_LEVEL], (unsigned char)(frame14 & 1));   /* $0EAD */
    ob_sfx_tick((unsigned char)(frame14 & 1));         /* $0EE9 */
    ob_boat_drift(frame14);                            /* $11BE */
    ob_sound_presence();                               /* 4e $0F19 */

    if (sw_os[OS_MODE] == 0) {
        gs_timer_tick();                               /* $1022 */
        gs_round_end_check();                         /* $1044 */
    } else {
        /* attract foreground: SFX counters cleared ($079F/$07A2) and the
         * title-music step advances once per 3 frames ($086A cadence). */
        sw_st[ST_SFX_SHOT] = 0;
        sw_st[ST_SFX_BOOM] = 0;
        if ((frame14 % 3) == 0) sw_st[0xB2]++;
    }
    gs_results_phase();                               /* $112C */
}