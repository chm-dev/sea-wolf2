/* Seawolf II NES port - 2A03 sound driver (Stage 6; rewritten 2026-12-16,
 * audible-path fixes 2026-12-17 "listen2").
 *
 * The Atari drives four POKEY channels from the deferred VBI; the live
 * POKEY captures (tests/data/atari_sound_*.json, docs/atari_sound_inventory.md)
 * are the reference.  This file reproduces that schedule on the 2A03 with the
 * corrected POKEY waveform semantics:
 *
 *   AUDC bits 7-5 select the distortion (Mapping the Atari, Altirra HW ref):
 *     $00..$0F  distortion 000 = 5-bit poly THEN 17-bit poly  -> NOISE
 *               (ch1 shot sweep, ch2 explosion)
 *     $22..$25  distortion 001 = 5-bit poly only              -> periodic buzz
 *               (ch3 while a type 5/6 target is live)
 *     $A0..$A7  distortion 101 = no poly (pure tone)          -> square tone
 *               (title voices 1-3, title voice 4, ch4 type-7 special)
 *   AUDC bits 3-0 = 4-bit volume; bit 4 (volume-only) is never written.
 *   AUDCTL = $00 all session -> 64 kHz clock, pure tone
 *     f = 63920 / (2 * (AUDF + 1)); noise clock = 63920 / (AUDF + 1).
 *
 * Channel plan (see docs/STAGE6_SOUND.md):
 *
 *   NES        attract (title tune)              play
 *   --------   -------------------------------   ---------------------------------
 *   pulse 1    voice 4 BASS (ch4, $A7..$A0)      ch4 type-7 tone ($A0|vol, vol fade)
 *   pulse 2    voice 3 (ch3, $A4, vol 4)         unused
 *   triangle   voice 1 (ch1, $A6, vol 6)         unused
 *   noise      silent (voice 4 no longer noisy)  ch2 boom > ch1 shot > ch3 buzz
 *
 * Round 3 (user listen 2026-12-17): the title bass "plunks" were on the NES
 * noise channel (short-LFSR pitched buzz) and the user rejected the timbre
 * ("should be a regular sine wave but is some sort of noise").  The POKEY
 * voice 4 is distortion 101 = a pure square tone with a 7..0 volume cycle, so
 * it now runs on pulse 1 at 50% duty with the REAL AUDF4 pitch (pulse_period of
 * mus_p4) and the scaled volume vol6(v4) - a clean periodic wave with the exact
 * pitch, timing and 7->0 pluck envelope.  The 3 upper voices always overlap
 * (real capture: 4 voices sound on 112/128 active steps, 3 on the other 16) and
 * the 2A03 has only 2 pulses + triangle for clean tones, so one upper voice has
 * to fold: voice 2 (the middle harmony, no chord-third) is dropped, voice 1
 * stays on the triangle and voice 3 stays on pulse 2.  (DMC was evaluated and
 * rejected: 1-bit delta loops are ~-20 dB SNR at the needed quiet voice level
 * and their loop-end reload lags pitch changes; see STAGE6_SOUND.md 0c.)
 * In play ch1/ch2 are noise, so the two pulse channels are free; ch4 moves to
 * pulse 1 and keeps its exact volume fade ($A6..$A1), and the one noise
 * channel is shared by ch2 (loudest), ch1, then ch3.
 *
 * AUDIBLE-PATH BUGS FIXED 2026-12-17 (the old gate compared register images
 * only and missed both):
 *  1. The noise length counter was never loaded: the boot wrote $400F while
 *     the channel was still disabled in $4015 (length load is ignored), and
 *     $4015 enable does not load a length counter.  Real APU state showed
 *     noise envelope.volume > 0 with lengthCounter == 0 -> the noise channel
 *     was completely silent, which killed the title bass AND the play shot,
 *     boom and ch3 buzz.  Boot now enables $4015 and then loads $400F
 *     (halt bit set -> the length counter stays loaded).
 *  2. Every title music step rewrote $4003/$4007 (and $4000) for both pulses
 *     and $400A/$400B/$4008 for the triangle every frame.  A $4003/$4007
 *     write RESETS the pulse sequencer (and restarts the envelope), so the
 *     two square voices were retriggered 20 times a second even on repeated
 *     notes: the user's "jagged, notes rapidly retriggered" title.  The
 *     driver now keeps a shadow of each APU register it owns and writes a
 *     register only when its value actually changes.  $4003/$4007 (length
 *     load + sequencer reset) is written only when the period's upper 3 bits
 *     change or after the channel was switched off; the pulse length counter
 *     stays loaded through the title's silent block (halt set), so the notes
 *     resume without a retrigger.  Triangle and bass are phase-continuous.
 *
 * Volume normalisation: the triangle has no volume control.  It carries
 * voice 1 (POKEY volume 6) and the other title voices are scaled by 15/6 so
 * the title balance is kept with the triangle at full level; play volumes are
 * 1:1 with the POKEY low nibble.
 *
 * SFX timing (verified against the captures): the SFX block runs on odd-$14
 * frames only; the envelope table index is the PRE-decrement counter value
 * (live: 267/267 shot, 92/92 boom; the old sound_model.py indexed the wrong
 * way).  The first boom write indexes 32 -> the contiguous-table quirk
 * (AUDF2 = $22, AUDC2 = $40 = volume 0).  This driver latches the register
 * values the Atari would have written (shot/boom) and selects the audible
 * noise voice from them each frame.
 *
 * Timing contract: nes_sound_step() runs after game_frame().  It does nothing
 * when game_frames did not advance (the main loop can skip a display frame;
 * the sound must still advance once per GAME frame, never compensate inside
 * this driver).
 *
 * INIT: the Atari INIT_SHARED writes AUDCTL=0 and AUDC1-4=0 (then $D20F=3).
 * Detected here on the START edge (game_start_edge), a mode change, and the
 * attract-timeout re-init (music step reset to 0 / timeout re-armed to $8F00
 * from the $01-$7F window).  Console-hold mute is not portable (the port has
 * no $02FC hold state); documented, not faked.
 */

#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../game_logic.h"
#include "nes_sound.h"

/* ---- APU register access (mos6502 absolute stores) ---- */
#define APU(a)  (*(volatile unsigned char *)(unsigned int)(a))

#define APU_DMC        0x4010u
#define APU_STATUS     0x4015u
#define APU_FRAME      0x4017u

/* 2A03 control layout (nesdev APU page):
 *   $4000/$4004 = DDLC VVVV  duty(7-6) halt(5) constant-volume(4) volume(3-0)
 *   $400C       = --LC VVVV
 * P_CTRL_BASE 0xB0 = 50% duty + halt + constant volume; N_CTRL_BASE 0x30 =
 * halt + constant volume.  Halt freezes the length counters. */
#define P_CTRL_BASE    0xB0u
#define N_CTRL_BASE    0x30u
#define EN_PULSES      0x03u   /* $4015 bits 0,1 */
#define EN_TRI         0x04u   /* $4015 bit 2 */
#define EN_NOISE       0x08u   /* $4015 bit 3 */
#define EN_BASE        (EN_PULSES | EN_NOISE)
#define TITLE_PVOL     10u     /* POKEY voice 2/3 volume 4 * 15/6 -> 10 */

/* ---- POKEY tables (tools/sound_model.py; re-checked against the image by
 * tables_from_image() and against the live POKEY captures by
 * tools/sound_validate.py --captures) ---- */

/* $1EC2 - shot AUDC1 envelope (distortion 000, volume 8 -> 0) */
static const unsigned char shot_ctrl[32] = {
    0x00, 0x00, 0x01, 0x01, 0x02, 0x02, 0x02, 0x03,
    0x03, 0x03, 0x04, 0x04, 0x04, 0x05, 0x05, 0x05,
    0x06, 0x06, 0x06, 0x07, 0x07, 0x07, 0x08, 0x08,
    0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08
};
/* $1EA2 AUDF1 envelope ($06 -> $00) mapped to the NES noise index: this is
 * shot_noise[shot_freq[pre]] precomputed (saves 7 bytes of ROM in the full
 * fixed bank).  AUDF 6->idx8, 5->7, 4->6, 3->6, 2->5, 1->4, 0->3. */
static const unsigned char shot_nidx_tab[32] = {
    8, 8, 8, 8, 8, 8, 8, 8,
    7, 7, 7, 7, 7, 7, 7, 7,
    6, 6, 6, 6, 6, 6, 6, 6,
    6, 6, 5, 5, 4, 4, 3, 3
};
/* $1EE2 - boom AUDC2 envelope (distortion 000, volume 0 -> 15) */
static const unsigned char boom_ctrl[32] = {
    0x00, 0x00, 0x01, 0x01, 0x01, 0x01, 0x01, 0x02,
    0x02, 0x02, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
    0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0C, 0x0C, 0x0D,
    0x0D, 0x0D, 0x0E, 0x0E, 0x0E, 0x0F, 0x0F, 0x0F
};
/* $1F22 - ch3 periodic (5-bit poly) volume pattern, indexed $14 & $0F; the
 * table is the same 8 values twice -> only 8 bytes stored, index & 7. */
static const unsigned char periodic3[8] = {
    0x22, 0x22, 0x23, 0x24, 0x25, 0x24, 0x23, 0x22
};
/* $1F32 - ch4 type-7 tone volume pattern, indexed ($14 >> 2) & $0F */
static const unsigned char periodic4[16] = {
    0xA6, 0xA6, 0xA5, 0xA5, 0xA4, 0xA4, 0xA3, 0xA3,
    0xA2, 0xA2, 0xA2, 0xA2, 0xA1, 0xA1, 0xA1, 0xA1
};
/* title pitch tables (X = $30B2 >> 2, active half only) */
static const unsigned char mus_p1[32] = {    /* $08C1 -> voice 1 (triangle) */
    0x6C, 0x6C, 0x6C, 0x6C, 0x55, 0x55, 0x48, 0x48,
    0x40, 0x40, 0x40, 0x55, 0x40, 0x40, 0x40, 0x40,
    0x35, 0x35, 0x35, 0x35, 0x2F, 0x2F, 0x48, 0x48,
    0x35, 0x35, 0x35, 0x35, 0x35, 0x35, 0x35, 0x35
};
/* voice 2's table ($08E1) is not used: voice 2 (middle harmony) is folded
 * (round 3, see the top comment) so the bass can take pulse 1. */
static const unsigned char mus_p3[32] = {    /* $0901 -> voice 3 (pulse 2) */
    0xAD, 0xAD, 0xAD, 0xAD, 0x90, 0x90, 0x6C, 0x6C,
    0x6C, 0x6C, 0x6C, 0x80, 0x6C, 0x6C, 0x6C, 0x6C,
    0x55, 0x55, 0x55, 0x55, 0x48, 0x48, 0x72, 0x72,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55
};
/* $0921 = voice 4 BASS AUDF4 (POKEY pitch 63920/(2*(AUDF4+1)) = 124.8..220.4 Hz).
 * Round 3: kept on a clean pulse waveform (50% square = POKEY pure tone) with
 * the real AUDF4 pitch; the old table mapped these to noise-channel indices. */
static const unsigned char mus_p4[32] = {
    0xD9, 0xD9, 0x90, 0x90, 0xD9, 0xD9, 0x90, 0x90,
    0xFF, 0xFF, 0xAD, 0xAD, 0xFF, 0xFF, 0xAD, 0xAD,
    0xD9, 0xD9, 0xAD, 0xAD, 0xC1, 0xC1, 0x90, 0x90,
    0xD9, 0xD9, 0x90, 0x90, 0xD9, 0xD9, 0xD9, 0xD9
};
/* POKEY noise clock 63920/(AUDF+1) -> NES noise period index (long mode,
 * 1789773/period nearest; shot AUDF 0..6 in shot_nidx above):
 *   AUDF 6->idx8(8860 Hz), 5->7(11186), 4->6(13983), 3->6, 2->5(18643),
 *   1->4(27965), 0->3(55930).  Boom AUDF $40..$5F (983..666 Hz) -> idx14
 *   (880 Hz) throughout.  ch3 AUDF $2C (1420 Hz) -> idx13 (1762 Hz bit
 *   clock) in short mode. */
#define BOOM_NOISE_IDX   14u
#define CH3_NOISE_IDX    13u

/* ---- conversions ---- */

/* pure tone: p = 111861/f - 1 with f = 63920/(2*(A+1)) => 3.5*(A+1) - 1 */
static unsigned pulse_period(unsigned a)
{
    unsigned p = (7u * (a + 1u) + 1u) / 2u - 1u;
    if (p > 2047u) p = 2047u;
    return p;
}

/* triangle: T = 1789773/(32*f) - 1 => 1.75*(A+1) - 1 */
static unsigned tri_period(unsigned a)
{
    unsigned p = (7u * (a + 1u) + 2u) / 4u - 1u;
    if (p > 2047u) p = 2047u;
    return p;
}

/* title volumes: v1 (POKEY 6) sits on the volume-less triangle at full level;
 * scale the other voices by 15/6 so the title balance is kept. */
static unsigned char vol6(unsigned char v)
{
    unsigned t = (unsigned)v * 15u + 3u;
    t /= 6u;
    if (t > 15u) t = 15u;
    return (unsigned char)t;
}

/* ---- driver state ---- */
static unsigned char prev_shot84, prev_boom85, prev_music;
static unsigned char prev_mode, prev_tout_hi;
static unsigned char shot_vol, shot_nidx;   /* latched ch1 register image */
static unsigned char boom_vol;              /* latched ch2 register image */
/* shadow of the registers the driver owns; 0xFF = value unknown / must write */
static unsigned char pulse_ctrl[2], pulse_lo[2], pulse_hi[2];
static unsigned char tri_on;                /* triangle voice enabled */
static unsigned char tri_lo, tri_hi;
static unsigned char ch4_on, ch4_vol;       /* pulse 1 currently the ch4 tone */
static unsigned char nz_per, nz_vol;        /* noise $400E / $400C held */
static unsigned char en_mask;               /* shadow of $4015 */
static unsigned char inited;
static unsigned int  prev_gf;               /* game_frames last processed */

static void set_en(unsigned char mask)
{
    if (mask == en_mask) return;
    en_mask = mask;
    APU(APU_STATUS) = mask;
}

/* title pulse note: write only what changed.  $4003/$4007 loads the length
 * counter but also RESETS the pulse sequencer (phase), so it is written only
 * when the period's upper 3 bits change (or the shadow was invalidated after
 * a mute) - never once per music step.  $4000/$4004 is written only when the
 * volume differs from the wanted one (the bass changes it every step; voice 3
 * keeps TITLE_PVOL).  A volume write does not reset the sequencer. */
static void pulse_note(unsigned char ch, unsigned period, unsigned char vol)
{
    unsigned int base = 0x4000u + 4u * (unsigned)ch;  /* 16-bit: $4000/$4004 */
    unsigned char lo = (unsigned char)period;
    unsigned char hi = (unsigned char)((period >> 8) & 7u);
    if (pulse_ctrl[ch] != (unsigned char)(P_CTRL_BASE | vol)) {
        pulse_ctrl[ch] = (unsigned char)(P_CTRL_BASE | vol);
        APU(base) = pulse_ctrl[ch];
    }
    if (lo != pulse_lo[ch]) {
        pulse_lo[ch] = lo;
        APU(base + 2u) = lo;
    }
    if (hi != pulse_hi[ch]) {
        pulse_hi[ch] = hi;
        APU(base + 3u) = (unsigned char)(0xF8u | hi);
    }
}

/* title triangle note: phase-continuous (no sequencer reset on writes).
 * $400B loads the length counter and also sets the linear reload flag; with
 * the control flag set ($4008=$FF) both counters stay alive without being
 * rewritten every frame.  Enable the channel first so $400B loads length. */
static void tri_note(unsigned period)
{
    unsigned char lo = (unsigned char)period;
    unsigned char hi = (unsigned char)((period >> 8) & 7u);
    if (!tri_on) {
        tri_on = 1;
        set_en(EN_BASE | EN_TRI);
        tri_lo = lo; tri_hi = hi;
        APU(0x400Au) = lo;
        APU(0x400Bu) = (unsigned char)(0xF8u | hi);
        APU(0x4008u) = 0xFFu;
    } else {
        if (lo != tri_lo) { tri_lo = lo; APU(0x400Au) = lo; }
        if (hi != tri_hi) {
            tri_hi = hi;
            APU(0x400Bu) = (unsigned char)(0xF8u | hi);
        }
    }
}

/* noise channel update: $400E (mode/period) and $400C (volume).  Neither
 * resets the LFSR, so pitch/volume changes are phase-continuous.  A zero
 * volume only closes the gate (period left alone). */
static void noise_set(unsigned char per, unsigned char vol)
{
    if (vol && per != nz_per) {
        nz_per = per;
        APU(0x400Eu) = per;
    }
    if (vol != nz_vol) {
        nz_vol = vol;
        APU(0x400Cu) = (unsigned char)(N_CTRL_BASE | vol);
    }
}

/* silence the audible state the way INIT does: AUDC1..4 <- 0 / noise off. */
static void apu_silence(unsigned char step)
{
    APU(0x4000u) = P_CTRL_BASE;
    APU(0x4004u) = P_CTRL_BASE;
    APU(0x400Cu) = N_CTRL_BASE;
    APU(0x4008u) = 0x00u;
    pulse_ctrl[0] = P_CTRL_BASE; pulse_ctrl[1] = P_CTRL_BASE;
    /* the pulse/triangle register shadows are stale after play (ch4 owned
     * pulse 1, $4008 was cleared); force the next title note to reload */
    pulse_lo[0] = 0xFFu; pulse_hi[0] = 0xFFu;
    pulse_lo[1] = 0xFFu; pulse_hi[1] = 0xFFu;
    tri_on = 0;
    ch4_on = 0;
    nz_vol = 0; nz_per = 0xFFu;     /* $400C already 0; period unknown */
    shot_vol = 0; shot_nidx = 0;
    boom_vol = 0;
    set_en(EN_BASE);              /* triangle off; pulses + noise stay enabled */
    prev_music = step;
    prev_shot84 = sw_st[ST_SFX_SHOT];
    prev_boom85 = sw_st[ST_SFX_BOOM];
}

void nes_sound_boot(void)
{
    APU(APU_DMC)    = 0x80u;   /* DMC off, IRQ inhibit */
    APU(APU_STATUS) = 0x00u;   /* all channels off, counters reset */
    APU(APU_FRAME)  = 0x40u;   /* frame counter: IRQ inhibit, 4-step */
    APU(0x4000u) = P_CTRL_BASE;
    APU(0x4001u) = 0x00u;      /* sweep off */
    APU(0x4002u) = 0x01u;
    APU(0x4003u) = 0xF8u;
    APU(0x4004u) = P_CTRL_BASE;
    APU(0x4005u) = 0x00u;
    APU(0x4006u) = 0x01u;
    APU(0x4007u) = 0xF8u;
    APU(0x4008u) = 0x00u;
    APU(0x400Au) = 0x00u;
    APU(0x400Bu) = 0x00u;
    APU(0x400Cu) = N_CTRL_BASE;
    APU(0x400Eu) = 0x00u;
    prev_shot84 = 0; prev_boom85 = 0; prev_music = 0;
    prev_mode = 0xFFu;         /* force mode-entry handling on frame 1 */
    prev_tout_hi = 0;
    shot_vol = 0; shot_nidx = 0;
    boom_vol = 0;
    pulse_ctrl[0] = P_CTRL_BASE; pulse_ctrl[1] = P_CTRL_BASE;
    pulse_lo[0] = 0xFFu; pulse_lo[1] = 0xFFu;   /* force $4002/$4006 */
    pulse_hi[0] = 0xFFu; pulse_hi[1] = 0xFFu;   /* force $4003/$4007 (length) */
    tri_on = 0;
    tri_lo = 0; tri_hi = 0xFFu;
    ch4_on = 0; ch4_vol = 0;
    nz_per = 0xFFu; nz_vol = 0;
    en_mask = 0;
    set_en(EN_BASE);           /* pulses + noise enabled, lengths 0 */
    /* The $400F above was ignored (noise disabled) and $4015 enable does not
     * load a length counter.  Load it now that the channel is enabled; halt
     * is set in $400C so it stays loaded.  WITHOUT THIS LINE the noise
     * channel (title bass, shot, boom, ch3) is silent. */
    APU(0x400Fu) = 0xF8u;
    prev_gf = 0;
    inited = 1;
}

void nes_sound_step(void)
{
    unsigned char mode;
    unsigned char f14;
    unsigned char step;
    unsigned char cur, cur2;
    unsigned char init_event;
    unsigned char cur_tout_hi;

    if (!inited) nes_sound_boot();

    /* Advance once per GAME frame (the main loop may skip display frames;
     * the game's sound schedule is per simulation frame, never per skipped
     * display frame). */
    if ((unsigned int)game_frames == prev_gf) return;
    prev_gf = (unsigned int)game_frames;

    mode = sw_os[OS_MODE];
    f14  = (unsigned char)game_frames;    /* the port's $14 (parity/phase)  */
    step = sw_st[0xB2];
    cur_tout_hi = sw_os[OS_TOUT_LO + 1];

    /* ---- INIT detection (Atari INIT_SHARED: AUDCTL=0, AUDC1-4=0) ----
     *  - START edge (INIT_GAME; the game_start_edge frame)
     *  - mode change (attract->play is START; play->attract is round end)
     *  - attract timeout re-init: music step reset NON-sequential to 0, or
     *    the timeout re-armed to $8F00 from the $01-$7F window. */
    init_event = 0;
    if (game_start_edge) init_event = 1;
    if (mode == 1 && prev_mode == 1) {
        if (step == 0 && prev_music != 0 && prev_music != 0xFF) init_event = 1;
        if (cur_tout_hi == 0x8Fu && sw_os[OS_TOUT_LO] == 0x00u &&
            prev_tout_hi >= 0x01u && prev_tout_hi <= 0x7Fu) init_event = 1;
    }
    prev_tout_hi = cur_tout_hi;

    if (mode != prev_mode || init_event) {
        apu_silence(step);
        prev_mode = mode;
        if (init_event) {
            /* INIT mutes for this frame; this is also the frame on which the
             * START early-exit leaves gs_sound_ch3/ch4 stale, so do not
             * program the play blocks until the next frame. */
            return;
        }
    }

    if (mode == 1) {
        /* ---- attract: title tune (4 voices) ---- */
        if (step != prev_music) {
            prev_music = step;
            if (step >= 0x80u) {
                /* silent half of the 128/128 block: AUDC1-4 <- 0 */
                if (pulse_ctrl[0] != P_CTRL_BASE) {
                    pulse_ctrl[0] = P_CTRL_BASE;
                    APU(0x4000u) = P_CTRL_BASE;
                }
                if (pulse_ctrl[1] != P_CTRL_BASE) {
                    pulse_ctrl[1] = P_CTRL_BASE;
                    APU(0x4004u) = P_CTRL_BASE;
                }
                if (tri_on) { tri_on = 0; set_en(EN_BASE); }
                noise_set(0, 0);
            } else {
                unsigned idx = (unsigned)(step >> 2) & 31u;
                unsigned char v4 = (unsigned char)((((step & 0x07u) ^ 0xA7u)) & 0x0Fu);
                /* voice 4 (BASS, AUDF4, vol 7..0) -> pulse 1, clean 50% square,
                 * real POKEY pitch and scaled volume (round 3; was noise) */
                pulse_note(0, pulse_period(mus_p4[idx]), vol6(v4));
                /* voice 3 -> pulse 2 (vol 4 -> 10) */
                pulse_note(1, pulse_period(mus_p3[idx]), TITLE_PVOL);
                /* voice 1 -> triangle (period exact, fixed full level) */
                tri_note(tri_period(mus_p1[idx]));
                /* voice 2 folded; noise channel silent in the title tune */
            }
        }
        return;
    }

    /* ---- play ---- */

    /* ch1/ch2 envelope writes: the Atari SFX block runs on odd-$14 frames and
     * writes table[PRE-decrement counter].  The port's ob_sfx_tick ran before
     * this call, so current+1 is the index the Atari used; the write happens
     * when the pre-decrement counter was nonzero. */
    if (f14 & 1u) {
        cur = sw_st[ST_SFX_SHOT];
        if (prev_shot84 || cur) {
            unsigned pre = (unsigned)cur + 1u;
            if (pre > 31u) pre = 31u;      /* safety; shot max pre = 31 */
            shot_vol = (unsigned char)(shot_ctrl[pre] & 0x0Fu);
            shot_nidx = shot_nidx_tab[pre];
        }
        cur2 = sw_st[ST_SFX_BOOM];
        if (prev_boom85 || cur2) {
            unsigned pre = (unsigned)cur2 + 1u;
            if (pre >= 32u)                /* contiguous-table edge */
                boom_vol = 0u;             /* AUDC2 = $40 -> volume 0 */
            else
                boom_vol = (unsigned char)(boom_ctrl[pre] & 0x0Fu);
        }
    }
    prev_shot84 = sw_st[ST_SFX_SHOT];
    prev_boom85 = sw_st[ST_SFX_BOOM];

    /* ch4 (type-7 special): pure tone AUDF4=$60, volume $A6..$A1 steps every
     * 4 frames -> pulse 1 with the exact volume and pitch.  Only changed
     * registers are written; the sequencer restarts once when the tone
     * starts after silence. */
    if (gs_sound_ch4) {
        unsigned char v = (unsigned char)(periodic4[(f14 >> 2) & 0x0Fu] & 0x0Fu);
        if (!ch4_on) {
            ch4_on = 1;
            ch4_vol = 0xFFu;
            APU(0x4002u) = (unsigned char)(pulse_period(0x60u) & 0xFFu);
            APU(0x4003u) = (unsigned char)(0xF8u | ((pulse_period(0x60u) >> 8) & 0x07u));
        }
        if (v != ch4_vol) {
            ch4_vol = v;
            pulse_ctrl[0] = (unsigned char)(P_CTRL_BASE | v);
            APU(0x4000u) = pulse_ctrl[0];
        }
    } else if (ch4_on) {
        ch4_on = 0;
        pulse_ctrl[0] = P_CTRL_BASE;
        APU(0x4000u) = P_CTRL_BASE;
    }

    /* ch3 (type 5/6): 5-bit-poly buzz, AUDF3=$2C, volume $1F22[$14 & 0F];
     * one NES noise channel for three POKEY noise voices: ch2 boom
     * (loudest) > ch1 shot > ch3 presence buzz. */
    {
        unsigned char v3 = gs_sound_ch3 ?
            (unsigned char)(periodic3[f14 & 0x07u] & 0x0Fu) : 0u;
        if (boom_vol)
            noise_set(BOOM_NOISE_IDX, boom_vol);
        else if (shot_vol)
            noise_set((unsigned char)(shot_nidx & 0x0Fu), shot_vol);
        else if (v3)
            noise_set((unsigned char)(0x80u | CH3_NOISE_IDX), v3);  /* short mode */
        else
            noise_set(0, 0);
    }

    /* play never uses the triangle; pulses 1/2 + noise stay enabled */
    set_en(EN_BASE);
}
