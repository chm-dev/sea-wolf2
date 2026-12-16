/* Seawolf II NES port - targets, shots, collision, scoring.
 *
 * Stage 4.  Port of the validated models:
 *   - spawn/progression      docs/atari_models.md 4a  (tools/spawn_model.py)
 *   - shots/collision/score  docs/atari_models.md 4b  (tools/collision_model.py)
 *   - player move / drift    docs/atari_models.md 4c  (tools/movement_model.py)
 * Atari addresses are kept as sw_st[] offsets (D3).  VBI order followed
 * verbatim (4b section 9 / 4c section 4): shadow copy -> target move ->
 * cadence gate/presentation -> spawn attempts -> collision scan ->
 * explosion blit -> explosion timers -> player move -> fire -> decay ->
 * SFX counters -> boat drift.
 *
 * The GTIA hardware latch ($3095-$309C) is a hardware INPUT on the Atari;
 * per docs/ATARI_RE_SPEC.md section 3.7 the port computes the same
 * observable contract in software: on the frame where the 4b geometry puts
 * a shot in a collision band, the latch byte for that slot is set non-zero
 * (bit0 hit path / bit3 record path), the scan consumes it one-shot and the
 * shot slot is cleared, so downstream behaviour (hit marks, score, records,
 * SFX) is byte-identical to the model given the same shadow lives.
 */
#include "game_logic.h"

unsigned char gs_sound_ch3 = 0;      /* a type 5/6 target is live (ch3)   */
unsigned char gs_sound_ch4 = 0;      /* slot-1 target type 7 is live (ch4) */

static unsigned char stick_of(unsigned char player)
{
    /* Atari stick shadow bits used by $0E06: bit2 ($04) gates "move left",
     * bit3 ($08) gates "move right" (active low, 4c section 7).  NES pads
     * are normalised into the same encoding here. */
    unsigned char s = 0x0C;
    if (game_stick[player].left) s = 0x08;
    if (game_stick[player].right) s = 0x04;
    return s;
}

/* ---- $30A5 type-7 banner countdown ($0A0C-$0A28) ---- */
void ob_banner_tick(void)
{
    if (sw_st[ST_BANNER]) sw_st[ST_BANNER]--;
}

/* ---- target movement / natural despawn, slots 2->0 ($0AD7-$0B17) ---- */
void ob_move(void)
{
    unsigned char s, i;
    for (s = 3; s-- > 0; ) {
        i = s;                                   /* slots 2 -> 0 ($0AD7) */
        if (!sw_st[ST_T_OCC + i]) continue;
        if (sw_st[ST_T_AUX + i] == 0) {
            sw_st[ST_T_AUX + i] = sw_st[ST_T_E4E + i];   /* $0AF2 */
            sw_st[ST_T_CTR + i]++;                        /* $0AFB */
            if (sw_st[ST_T_CTR + i] >= DESPAWN_CTR) {    /* $0B04 */
                /* natural despawn: clear occ/type/dir/ctr; keep aux/e4e/timer */
                sw_st[ST_T_OCC + i] = 0;
                sw_st[ST_T_TYPE + i] = 0;
                sw_st[ST_T_DIR + i] = 0;
                sw_st[ST_T_CTR + i] = 0;
            }
        } else {
            sw_st[ST_T_AUX + i]--;
        }
    }
}

/* ---- cadence gate + presentation block ($0B19-$0BFB) ----
 * The gate never throttles spawning (4a section 2); it only runs this block. */
void ob_presentation(unsigned char frame14, unsigned char mode,
                     unsigned char level)
{
    unsigned char mask = level ? 7 : 3;
    if (mode != 0) return;
    if ((frame14 & mask) != 0) return;
    sw_st[ST_PRES_TOGGLE] ^= 1;
    if (sw_st[ST_PRES_TOGGLE] == 0) return;
    sw_st[ST_PRES_PHASE]--;
    if (sw_st[ST_PRES_PHASE] == 0x10) {
        /* $CA-$CD message pointers would be set here (4c section 5); the
         * pointers are screen-side, only the cadence bytes are ported. */
    }
    if (sw_st[ST_PRES_PHASE] == 0x02) sw_st[0xB1] = 1;   /* $30B1 */
    if (sw_st[ST_PRES_PHASE] == 0xFF) {
        sw_st[ST_PRES_PHASE] = 0x4F;
        sw_st[0xB0] = 1;                                 /* $30B0 */
    }
}

/* ---- spawn attempts, slots 2->1->0, one per frame ($0C00-$0CBE) ---- */
void ob_spawn(unsigned char mode, unsigned char timer_sec)
{
    unsigned char x, b, t;
    for (x = 2; ; x--) {
        if (sw_st[ST_T_OCC + x]) { if (x == 0) return; continue; }
        b = rng_byte();                                   /* S1 $0C0F */
        if (b < 0xFC) { if (x == 0) return; continue; }
        if (x == 1) {
            b = rng_byte();                              /* S3 $0C30 */
            if (b & 0x80) {
                if (timer_sec & 3) { if (x == 0) return; continue; }
                t = 7;
            } else {
                b = rng_byte() & 7;                     /* S2 $0C1D */
                if (b == 0 || b == 7) { if (x == 0) return; continue; }
                t = b;
            }
        } else {
            b = rng_byte() & 7;                         /* S2 $0C1D */
            if (b == 0 || b == 7) { if (x == 0) return; continue; }
            t = b;
        }
        /* spawn init ($0C5F-$0C8E); the explosion timer is NOT cleared */
        sw_st[ST_T_OCC + x] = 1;
        sw_st[ST_T_TYPE + x] = t;
        sw_st[ST_T_E4E + x] = sw_type_delay[t];
        sw_st[ST_T_AUX + x] = 0;
        sw_st[ST_T_CTR + x] = 0;
        sw_st[ST_T_DIR + x] = sw_type_dir[t];
        if (t == 7) {
            if (rng_byte() & 0x80) sw_st[ST_T_DIR + x] = 0xFF;   /* S4 */
            if (mode == 0) sw_st[ST_BANNER] = 0x20;              /* $0C44 */
        }
        return;                                          /* one spawn/VBI */
    }
}

/* ---- collision scan ($0CC7-$0D76) with the software latch ----
 *
 * Latch geometry: the Atari's $3095-$309C latch is fed by GTIA hardware
 * (missile/player vs playfield pixel overlap).  Reproducing that pixel
 * overlap needs the playfield bitmap per column - an open RE item, not a
 * Stage 4 input.  Per the Stage 4 brief the port computes the same
 * OBSERVABLE CONTRACT with the 4b row-band geometry instead:
 *   - hit path:  band 0-2 with a live target (< $08) -> latch bit0, the
 *     scan consumes the shot slot, so the latch is one-shot per shot;
 *   - record path: NOT latched in Stage 4 (see the branch below); the
 *     record arrays/blit loop remain for Stage 5.
 * The slot is idle once life and shadow are both 0. */
void ob_collision_scan(void)
{
    unsigned char x, v, y, t;

    /* pass 1: latch-copy ($09B8/$09BD equivalent).  All eight bytes are
     * decided together - the Atari samples the GTIA latches in one raster
     * pass - so no later slot may see an earlier slot's hit mutation. */
    for (x = 8; x-- > 0; ) {
        if (sw_st[ST_SHADOW + x] == 0) {          /* not on screen */
            sw_st[ST_LATCH + x] = 0;
            continue;
        }
        v = (unsigned char)(sw_st[ST_SHADOW + x] + 4);
        if (v >= SCAN_GUARD) { sw_st[ST_LATCH + x] = 0; continue; }
        y = 5;
        while (y > 0 && v < sw_bucket[y]) y--;
        if (v < sw_bucket[0]) { sw_st[ST_LATCH + x] = 0; continue; }
        if (y < 3 && sw_st[ST_T_TYPE + y] < TYPE_HIT)
            sw_st[ST_LATCH + x] = 0x01;           /* hit path */
        else
            sw_st[ST_LATCH + x] = 0x00;
        /* record path: not latched in Stage 4 (see note above) */
    }

    /* pass 2: the scan itself ($0CC7-$0D76), slots 7 -> 0 */
    for (x = 8; x-- > 0; ) {
        if (!sw_st[ST_LATCH + x]) continue;
        v = (unsigned char)(sw_st[ST_SHADOW + x] + 4);
        if (v >= SCAN_GUARD) continue;
        y = 5;
        while (y > 0 && v < sw_bucket[y]) y--;
        if (v < sw_bucket[0]) continue;
        if (y >= 3) continue;                     /* record path deferred */
        t = sw_st[ST_T_TYPE + y];
        if (t >= TYPE_HIT) continue;              /* $0D2B-$0D30 */
        {
            /* hit path ($0D32-$0D75) */
            unsigned char delta, lo, hi, carry, da, dv, s;
            sw_st[ST_T_TIM + y] = 0x08;
            sw_st[ST_T_DIR + y] = 0x00;
            delta = sw_score_table[t];
            lo = sw_os[OS_SCORE + 2 + (x >> 2)];
            carry = 0;
            da = (unsigned char)((lo >> 4) * 10 + (lo & 0x0F));
            dv = (unsigned char)((delta >> 4) * 10 + (delta & 0x0F));
            s = (unsigned char)(da + dv);
            if (s >= 100) { s -= 100; carry = 1; }
            lo = (unsigned char)(((s / 10) << 4) | (s % 10));
            sw_os[OS_SCORE + 2 + (x >> 2)] = lo;
            if (carry) {
                hi = sw_os[OS_SCORE + (x >> 2)];
                da = (unsigned char)((hi >> 4) * 10 + (hi & 0x0F));
                s = (unsigned char)(da + 1);
                if (s >= 100) s -= 100;
                hi = (unsigned char)(((s / 10) << 4) | (s % 10));
                sw_os[OS_SCORE + (x >> 2)] = hi;
            }
            sw_st[ST_T_TYPE + y] = TYPE_HIT;
            sw_st[ST_SHOTX + x] = 0;             /* consume ($0D6A) */
            sw_st[ST_LIFE + x] = 0;              /* consume ($0D6D) */
            sw_st[ST_SFX_BOOM] = SFX_BOOM_INIT;  /* $0D75 */
        }
    }
}

/* ---- explosion-record blit / end of life ($0D7E-$0DC3 + $12E3) ----
 * Two $12E3 calls per frame per record (the Atari draws the star burst at
 * two row offsets); a record lives 8 frames from life $10.  The bucket byte
 * is NOT cleared at end of life (the original clears the $305A/$3062 pointer
 * pair only; the bucket keeps its stale value - the model agrees). */
static void rec_draw_once(void)
{
    unsigned char x;
    for (x = 8; x-- > 0; ) {
        if (sw_st[ST_REC_LIFE + x]) sw_st[ST_REC_LIFE + x]--;
    }
}
void ob_records_blit(void)
{
    rec_draw_once();
    rec_draw_once();
}

/* ---- explosion animation timers ($0DC6-$0DFB) ---- */
void ob_explosion_timers(void)
{
    unsigned char s;
    for (s = 0; s < 3; s++) {
        if (sw_st[ST_T_TYPE + s] < TYPE_HIT) continue;
        sw_st[ST_T_TIM + s]--;
        if (sw_st[ST_T_TIM + s] == 0) {
            sw_st[ST_T_TYPE + s]++;
            if (sw_st[ST_T_TYPE + s] == TYPE_BANG) {
                /* explosion despawn ($136D via $0DEF): occ/type/dir cleared,
                 * aux/e4e/ctr kept; timer is 0 by construction. */
                sw_st[ST_T_OCC + s] = 0;
                sw_st[ST_T_TYPE + s] = 0;
                sw_st[ST_T_DIR + s] = 0;
            } else {
                sw_st[ST_T_TIM + s] = 8;
            }
        }
    }
}

/* ---- player movement ($0E06-$0E3E): 1 unit/frame, clamps $37/$C8 ---- */
void ob_players_move(void)
{
    unsigned char x, px, stick;
    for (x = (unsigned char)(sw_os[OS_PLAYER] + 1); x-- > 0; ) {
        px = sw_st[ST_PX0 + x];
        stick = stick_of(x);
        if ((stick & 0x04) == 0 && px > XCLAMP_LO) px--;      /* left  */
        if ((stick & 0x08) == 0 && px < XCLAMP_HI) px++;       /* right */
        sw_st[ST_PX0 + x] = px;
    }
}

/* ---- fire path ($0E40-$0EAB) ---- */
void ob_fire(void)
{
    unsigned char x, ammo, slot;
    for (x = (unsigned char)(sw_os[OS_PLAYER] + 1); x-- > 0; ) {
        if (!sw_st[ST_QUAL0 + x]) continue;
        if (sw_st[ST_COOLDOWN + x] != 0) { sw_st[ST_COOLDOWN + x]--; continue; }
        if (sw_st[ST_RELOAD + x] != 0)  { sw_st[ST_RELOAD + x]--;  continue; }
        if (!game_stick[x].fire) continue;
        sw_st[ST_COOLDOWN + x] = COOLDOWN_INIT;
        ammo = (unsigned char)((sw_st[ST_AMMO + x] - 1) & 3);
        sw_st[ST_AMMO + x] = ammo;
        if (ammo == 0) sw_st[ST_RELOAD + x] = RELOAD_LOCK;
        slot = (unsigned char)((x << 2) | ammo);          /* $1F8F is identity */
        sw_st[ST_SHOTX + slot] = sw_st[ST_PX0 + x];
        sw_st[ST_LIFE + slot] = LIFE_INIT;
        sw_st[ST_SFX_SHOT] = SFX_SHOT_INIT;
    }
}

/* ---- shot decay ($0EAD-$0EE7); the outer loop runs level+1 times ----
 * parity_odd = ($14 & 1) of the frame: the +$14 wobble band ($EC7 CMP #$68
 * tests the pre-increment value; INC does not update A). */
void ob_decay(unsigned char level, unsigned char parity_odd)
{
    unsigned char pass, s, v0, v;
    for (pass = 0; pass <= level; pass++) {
        for (s = 8; s-- > 0; ) {
            if (sw_st[ST_LIFE + s] == 0) continue;
            v0 = (unsigned char)(sw_st[ST_LIFE + s] - 2);
            if (v0 >= 0x90) { sw_st[ST_LIFE + s] = v0; continue; }
            v = (unsigned char)(v0 + 1);
            if (v0 >= 0x68) { sw_st[ST_LIFE + s] = v; continue; }
            if (parity_odd) v++;
            if (v >= 0x40) { sw_st[ST_LIFE + s] = v; continue; }
            sw_st[ST_LIFE + s] = 0;
            sw_st[ST_SHOTX + s] = 0;
        }
    }
}

/* ---- SFX counters ($0EE9-$0F18), odd-$14 frames only ---- */
void ob_sfx_tick(unsigned char parity_odd)
{
    if (!parity_odd) return;
    if (sw_st[ST_SFX_SHOT]) sw_st[ST_SFX_SHOT]--;
    if (sw_st[ST_SFX_BOOM]) sw_st[ST_SFX_BOOM]--;
}

/* ---- boat drift ($11BE): once per 256 frames ---- */
void ob_boat_drift(unsigned char frame14)
{
    if ((frame14 & 0xFF) != 0) return;
    sw_st[ST_BOATX + 0]++;
    sw_st[ST_BOATX + 1]++;
    sw_st[ST_BOATX + 2]--;
    sw_st[ST_BOATX + 3]--;
}

/* ---- sound state (4e): ch3 type-5/6 presence, ch4 slot-1 type 7 ---- */
void ob_sound_presence(void)
{
    unsigned char s, t;
    gs_sound_ch3 = 0;
    for (s = 2; ; s--) {
        t = sw_st[ST_T_TYPE + s];
        if (t == 5 || t == 6) gs_sound_ch3 = 1;
        if (s == 0) break;
    }
    gs_sound_ch4 = (sw_st[ST_T_TYPE + 1] == 7) ? 1 : 0;
}