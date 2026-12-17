/* Seawolf II NES port - 2A03 sound driver (Stage 6, rewritten 2026-12-16).
 *
 * Realises the Atari POKEY sound (live captures tests/data/atari_sound_*.json,
 * docs/atari_sound_inventory.md, docs/STAGE6_SOUND.md) on the NES APU.  Pure
 * output side: reads the mirrored game state (sw_st/sw_os, gs_sound_ch3/ch4,
 * game_frames) and writes $4000-$4017; it never feeds back into game logic.
 *
 * Channel plan (see docs/STAGE6_SOUND.md):
 *   attract: voice1 triangle, voice3 pulse2, voice4 (bass) pulse1 as a clean
 *            50% square with the real AUDF4 pitch and scaled volume cycle
 *            (round 3: was short-mode noise; voice 2 folded)
 *   play:    ch4 type-7 pure tone -> pulse1 (exact volume fade)
 *            ch2 boom > ch1 shot > ch3 buzz -> the single noise channel
 */
#ifndef NES_SOUND_H
#define NES_SOUND_H

/* APU bring-up: frame counter, channel reset, clean silent state.
 * Called once from platform_boot() before the first frame. */
void nes_sound_boot(void);

/* One per GAME frame (no-op when game_frames did not advance).  Called from
 * platform_frame() right after game_frame() so the envelope/music/ch3/ch4
 * writes land on the same frame the ported state machine updated
 * ($3084/$3085/$30B2, $14 parity). */
void nes_sound_step(void);

#endif /* NES_SOUND_H */
