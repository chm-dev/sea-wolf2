/* Seawolf II NES port - mirrored Atari state, INIT chain, timer, round end.
 *
 * Stage 4.  Port of flow model docs/atari_models.md 4d (validated against
 * the 11 golden traces, 0 mismatches / 1,542,240 bytes) plus the block-clear
 * half of INIT_SHARED ($0628-$0787).  All addresses/offsets are the Atari's
 * (D3): sw_st[i] is $3000+i, sw_os[i] is $04C0+i.
 *
 * Deviations from the Atari, documented in docs/STAGE4_GAMEPLAY.md:
 *  - the console-hold VBI exit ($02FC latch) has no NES equivalent; SELECT/
 *    OPTION apply as immediate edges (gate G2 provisional mapping D14);
 *  - the attract-timeout window check runs every frame (the original's
 *    ~3-frame foreground cadence is an OS artifact, 4d section 6);
 *  - held START does not re-run INIT every frame (edge only);
 *  - the message row "$26C6 NEXT BONUS TIME AT" is screen-side (Stage 5);
 *    the threshold/timer changes themselves are ported.
 */
#include "game_logic.h"

unsigned char sw_st[ST_LEN];
unsigned char sw_os[OS_LEN];
/* screen-side latches (Stage 5): set by the bonus-continuation branch
 * ($10E1 -> $10E8 message write), cleared by INIT_SHARED on every init */
unsigned char gs_msg = 0;

const unsigned char sw_score_table[8] = { 0x00, 0x01, 0x01, 0x03, 0x03,
                                          0x05, 0x05, 0x10 };   /* $11D5 */
const unsigned char sw_type_delay[8]  = { 0x00, 0x01, 0x01, 0x01,
                                          0x01, 0x00, 0x00, 0x01 };  /* $15DD */
const unsigned char sw_type_dir[8]    = { 0x00, 0xFF, 0x01, 0xFF,
                                          0x01, 0xFF, 0x01, 0x01 };  /* $15E7 */
const unsigned char sw_bucket[6]      = { 0x40, 0x50, 0x60, 0x70,
                                          0x80, 0x90 };         /* $1F5A */

/* ---- BCD helpers (same truth tables as the 6502 SED sequences) ---- */
static unsigned char bcd_add(unsigned char a, unsigned char v, unsigned char *carry)
{
    unsigned char da = (unsigned char)((a >> 4) * 10 + (a & 0x0F));
    unsigned char dv = (unsigned char)((v >> 4) * 10 + (v & 0x0F));
    unsigned char s = (unsigned char)(da + dv + *carry);
    *carry = 0;
    if (s >= 100) { s -= 100; *carry = 1; }
    return (unsigned char)(((s / 10) << 4) | (s % 10));
}

static unsigned char bcd_dec1(unsigned char a)
{
    unsigned char lo = (unsigned char)(a & 0x0F);
    unsigned char hi = (unsigned char)(a >> 4);
    if (lo == 0) { lo = 9; hi = (unsigned char)((hi - 1) & 0x0F); }
    else lo--;
    return (unsigned char)((hi << 4) | lo);
}

/* ---- INIT_SHARED ($0628) effects inside the modelled windows ---- */
static void init_shared(void)
{
    unsigned char i;
    for (i = 0; i < ST_LEN; i++) sw_st[i] = 0;      /* $3000-$30FF clear */
    gs_msg = 0;                                     /* message row cleared */
    sw_st[ST_QUAL0] = 1;                            /* $30A8=$30A9=$01   */
    sw_st[ST_QUAL0 + 1] = 1;
    sw_st[ST_PRES_PHASE] = 0x9F;                   /* $307B init        */
    sw_st[ST_PX0] = INIT_PX0;                      /* $308D=$60         */
    sw_st[ST_PX1] = INIT_PX1;                      /* $308E=$A0         */
    sw_st[ST_TIMER] = TIMER_INIT;                  /* $3087=$99 ($076A) */
    sw_st[0x3B] = 0x40; sw_st[0x3C] = 0x48;       /* surface boats ($0941) */
    sw_st[0x3D] = 0xC0; sw_st[0x3E] = 0xC8;
    sw_os[OS_SCORE] = sw_os[OS_SCORE + 1] = 0;     /* $04C0..$04C5=0    */
    for (i = 1; i < 6; i++) sw_os[OS_SCORE + i] = 0;
    sw_os[OS_TOUT_LO] = 0; sw_os[OS_TOUT_LO + 1] = 0;
    sw_os[0x0B] = 0x0F;                            /* $04CB=$0F ($0667) */
    ob_track_reset();                              /* round 3: xb/wave-k/mines */
}

void gs_init_attract(void)
{
    init_shared();
    sw_os[OS_MODE] = 1;                            /* $0602 */
    sw_os[OS_TOUT_LO] = 0x00; sw_os[OS_TOUT_LO + 1] = 0x8F;   /* $8F00  */
}

void gs_init_game(void)
{
    sw_os[OS_MODE] = 0;                            /* $0619 */
    /* scores cleared by init_shared; best/player/level survive (4d section 3) */
    init_shared();
}

/* ---- timer block ($1022-$1041), mode 0 only ---- */
void gs_timer_tick(void)
{
    if (sw_os[OS_MODE] != 0) return;
    sw_st[ST_TIMER_DIV]++;
    if (sw_st[ST_TIMER_DIV] == TIMER_DIV) {
        sw_st[ST_TIMER_DIV] = 0;
        sw_st[ST_TIMER] = bcd_dec1(sw_st[ST_TIMER]);
        sw_st[ST_ELAPSED]++;
    }
}

/* ---- round end at expiry ($1044-$112B) ---- */
void gs_round_end_check(void)
{
    unsigned char x, s_hi, s_mid, s_lo, b_hi, b_mid, b_lo, copy;
    unsigned char carry, lo, hi;

    if (sw_os[OS_MODE] != 0 || sw_st[ST_TIMER] != 0) return;

    /* best-score copy, X=1 then X=0, whole-triple lexicographic ($1056) */
    for (x = 1; x != 0xFF; x--) {
        s_hi = sw_os[OS_SCORE + x];
        s_mid = sw_os[OS_SCORE + 2 + x];
        s_lo = sw_os[OS_SCORE + 4 + x];
        b_hi = sw_os[OS_BEST + 2];
        b_mid = sw_os[OS_BEST + 1];
        b_lo = sw_os[OS_BEST + 0];
        copy = 0;
        if (s_hi > b_hi) copy = 1;
        else if (s_hi == b_hi) {
            if (s_mid > b_mid) copy = 1;
            else if (s_mid == b_mid && s_lo >= b_lo) copy = 1;
        }
        if (copy) {
            sw_os[OS_BEST + 0] = s_lo;
            sw_os[OS_BEST + 1] = s_mid;
            sw_os[OS_BEST + 2] = s_hi;
        }
        if (x == 0) break;
    }

    sw_st[ST_ROUNDS]++;                                    /* $1089 */

    /* threshold re-arm: BCD(5 + 45*$30A6) ($1092-$10AE); the high pair only
     * ever receives the low pair's carry (flow_model._round_end) */
    lo = THRESH_BASE; hi = 0;
    for (x = 0; x < sw_st[ST_ROUNDS]; x++) {
        unsigned char c2;
        carry = 0;
        lo = bcd_add(lo, BONUS_STEP, &carry);
        hi = bcd_add(hi, carry, &c2);       /* high pair takes the carry */
    }
    sw_st[ST_THR_LO] = lo;
    sw_st[ST_THR_LO + 1] = hi;

    /* qualification flags, X=1 then X=0 ($10B0-$10CC) */
    for (x = 1; x != 0xFF; x--) {
        sw_st[ST_QUAL0 + x] = 0;
        s_hi = sw_os[OS_SCORE + x];
        s_mid = sw_os[OS_SCORE + 2 + x];
        if (s_hi > sw_st[ST_THR_LO + 1] ||
            (s_hi == sw_st[ST_THR_LO + 1] && s_mid >= sw_st[ST_THR_LO]))
            sw_st[ST_QUAL0 + x] = 1;
        if (x == 0) break;
    }

    /* attract timeout re-arm $8F00 before the branch ($10CF) */
    sw_os[OS_TOUT_LO] = 0x00; sw_os[OS_TOUT_LO + 1] = 0x8F;

    if (sw_st[ST_QUAL0] || sw_st[ST_QUAL0 + 1]) {
        /* bonus continuation ($10E1): timeout high byte zeroed, threshold
         * += BCD $45, timer re-armed to $30, mode stays 0.  The "NEXT BONUS
         * TIME AT" message row ($10E8) is the screen-side gs_msg latch. */
        gs_msg = 1;
        sw_os[OS_TOUT_LO + 1] = 0x00;
        carry = 0;
        lo = bcd_add(sw_st[ST_THR_LO], BONUS_STEP, &carry);
        hi = sw_st[ST_THR_LO + 1];
        if (carry) hi = bcd_add(hi, 1, &carry);
        sw_st[ST_THR_LO] = lo;
        sw_st[ST_THR_LO + 1] = hi;
        sw_st[ST_TIMER] = 0x30;                          /* $111C */
        sw_os[OS_MODE] = 0;                             /* $1121 */
    } else {
        sw_os[OS_MODE] = 1;                             /* $1128 */
    }
}

/* ---- results block ($112C-$1180): shot-X clears while unqualified ---- */
void gs_results_phase(void)
{
    unsigned char i;
    if (!sw_st[ST_ROUNDS]) return;
    if (!sw_st[ST_QUAL0]) {
        for (i = 0; i < 4; i++) sw_st[ST_SHOTX + i] = 0;       /* $113C */
    }
    if (!sw_st[ST_QUAL0 + 1]) {
        for (i = 4; i < 8; i++) sw_st[ST_SHOTX + i] = 0;       /* $1164 */
    }
}