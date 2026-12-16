/* Seawolf II NES port - shared geometry / timing constants.
 *
 * The Atari original is 320x216 (ANTIC: 40 columns x 27 rows of 8-scanline
 * cells).  The NES gameplay window is 256x216 = 32 x 27 tiles of 8 px, placed
 * at y=8 (one 8 px border row above, two below) so the picture rows keep their
 * 1:1 vertical scale.  Picture content is resampled 0.8x horizontally
 * (gate G1); see tools/gen_nes_art.py and docs/STAGE2_BUILD.md.
 */
#ifndef CONFIG_H
#define CONFIG_H

/* NES screen / gameplay window */
#define NES_SCREEN_W      256
#define NES_SCREEN_H      240
#define GAME_COLS         32              /* tiles across the gameplay window */
#define GAME_ROWS         27              /* tiles down  the gameplay window */
#define GAME_W            (GAME_COLS * 8)   /* 256 */
#define GAME_H            (GAME_ROWS * 8)   /* 216 */
#define GAME_X            0
#define GAME_Y            8               /* first gameplay tile row */

/* Atari source geometry (must match tools/atari_dlkit.py) */
#define ATARI_COLS        40
#define ATARI_ROWS        27
#define ATARI_W           320
#define ATARI_H           216

/* horizontal resample for picture rows: x_atari = (x_nes*5 + 2) / 4 */
#define HSCALE_NUM        5
#define HSCALE_DEN        4

/* text: 32 columns of 8 px fit the 256 px window (Atari has 40) */
#define TEXT_COLS         32

/* frame timing (NTSC): 60.0988 fps nominal; sys_time ticks each vblank */
#define FPS_NOMINAL       60

#endif /* CONFIG_H */