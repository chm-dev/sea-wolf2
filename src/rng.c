/* Seawolf II NES port - equivalent RNG (gate G3 decision).
 *
 * G3 (user, 2026-12-15): an equivalent software generator that preserves the
 * four POKEY $D20A call-site odds is accepted; no LFSR/phase exactness
 * (docs/atari_models.md 4a section 9).  The call-site structure in ob_spawn()
 * keeps reads in the S1/S2/S3/S4 order and consumption rules, so the
 * per-slot probabilities match: gate 1/64, type uniform 1..6 with the 25%
 * reject, special/sign 50/50, slot-1 halving.
 *
 * xorshift32 with the masks of tools/rng_model.py UniformSource, held in an
 * `unsigned long` and masked to 32 bits so SDCC (16-bit int) and the host
 * harness agree byte-for-byte.  Seedable/resettable per round.
 */
#include "game_logic.h"

static unsigned long rng_s = 0x5EEDUL;

void rng_seed(unsigned long seed)
{
    rng_s = (seed & 0xFFFFFFFFUL) | 1UL;      /* 0 is the invalid state */
}

unsigned char rng_byte(void)
{
    unsigned long x = rng_s;
    x ^= (x << 13) & 0xFFFFFFFFUL;
    x ^= (x >> 17);
    x ^= (x << 5) & 0xFFFFFFFFUL;
    rng_s = x & 0xFFFFFFFFUL;
    return (unsigned char)(x & 0xFFUL);
}