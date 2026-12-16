/* Seawolf II NES port - 2A03 sound driver (Stage 6).
 *
 * Realises the Atari POKEY sound (docs/atari_sound_inventory.md + 4e model)
 * on the NES APU.  Pure output side: reads the mirrored game state
 * (sw_st/sw_os, gs_sound_ch3/ch4, game_frames) and writes $4000-$4017;
 * it never feeds back into the game logic.  See docs/STAGE6_SOUND.md.
 */
#ifndef NES_SOUND_H
#define NES_SOUND_H

/* APU bring-up: frame counter, channel reset, clean silent state.
 * Called once from platform_boot() before the first frame. */
void nes_sound_boot(void);

/* One per-frame sound pass.  Called from platform_frame() right after
 * game_frame() so the envelope music/SFX/ch3/ch4 writes land on the same
 * frame the ported state machine updated ($3084/$3085/$30B2, $14 parity). */
void nes_sound_step(void);

#endif /* NES_SOUND_H */