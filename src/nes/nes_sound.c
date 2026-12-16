/* Seawolf II NES port - 2A03 sound driver (Stage 6).
 *
 * The Atari drives four POKEY channels from the deferred VBI
 * (docs/atari_sound_inventory.md = SND; docs/ATARI_RE_SPEC.md section 7;
 * state machine docs/atari_models.md 4e).  This file reproduces that
 * schedule on the 2A03.  It is pure output: it reads the mirrored game
 * state (sw_st/sw_os, gs_sound_ch3/ch4, game_frames) and writes
 * $4000-$4017; nothing here feeds back into the game logic.
 *
 * Channel allocation (G4 design decision, docs/STAGE6_SOUND.md):
 *
 *   NES channel   attract (title)          play
 *   ------------  ----------------------   ------------------------------
 *   pulse 1       title voice 1 ($A6)     ch1 shot SFX ($3084 envelope)
 *   pulse 2       title voice 2 ($A4)     ch2 boom SFX ($3085 envelope)
 *   triangle      title voice 3 ($A4)     ch4 type-7 presence tone
 *   noise         (silent - voice 4       ch3 type-5/6 periodic noise
 *                  dropped, see G4)
 *
 * Title voice 4 ($0921 table, $A7..$A0 volume cycle) has no 2A03
 * equivalent: the four POKEY voices need four tonal channels but the
 * 2A03 has two pulses + one triangle.  It is dropped rather than
 * re-voiced as noise (a tonal 3.5-6 kHz line as broadband hiss would be
 * a worse lie than silence); the three tonal voices keep their exact
 * pitch tables.  PORTING_PLAN gate G4 / section 2.5.
 *
 * POKEY -> 2A03 conversion (documented in info/LESSONS.md "Sound",
 * River Raid; re-stated in docs/atari_sound_inventory.md section 5 and
 * docs/ATARI_RE_SPEC.md section 7): with AUDCTL = $00 the game's
 * channels run on the ~64 kHz clock, so
 *
 *   f_pokey = 63920 / (2 * (AUDF + 1))          [Hz]
 *   pulse period  P = 111861/f - 1 = 7*(A+1)/2 - 1   (rounded)
 *   triangle period T = 1789773/(32*f) - 1
 *                   = 7*(A+1)/4 - 1                    (rounded)
 *
 * (The 1.7897725 MHz "fast clock" reading of the same registers would
 * put every tone of this game above ~8 kHz and the shot sweep above
 * audibility; the 63920 conversion is the one the workspace validated
 * on River Raid and the one that yields the musical ranges below.)
 *
 * AUDC decode (SND section 0): bits 7-5 = poly/distortion mask, bits
 * 3-0 = volume.  $00..$0F (ch1/ch2) = undistorted divider = square ->
 * pulse channels at 50% duty; $22..$25 (ch3) = poly 001 -> noise
 * channel; $A0..$A7 family = pure tones -> pulse (title v1/v2) or
 * triangle (title v3, ch4).  Volume nibbles map 1:1 onto the NES
 * constant-volume registers.
 *
 * Timing contract: nes_sound_step() runs once per frame right after
 * game_frame(), so
 *   - the SFX envelopes fire on the same odd-$14 frames the ported
 *     ob_sfx_tick() decrements $3084/$3085 (game_frames parity),
 *   - the title tune steps on the same frames game.c advances $30B2
 *     (every 3rd frame in attract),
 *   - ch3/ch4 follow gs_sound_ch3/gs_sound_ch4 every play frame,
 * exactly like the Atari VBI blocks ($0EE9/$0F1E/$0F4A).
 *
 * The SFX envelope index is the PRE-decrement counter value (SND
 * section 3 correction): the write for a frame uses table[counter]
 * with counter the value before ob_sfx_tick() decremented it.  The
 * driver detects "a write happened this frame" by comparing
 * $3084/$3085 against their previous-frame values, which also covers
 * the fire-on-an-odd-frame case (set $1F then decremented to $1E in
 * the same VBI -> index $1F) and the re-fire case.
 *
 * Boom envelope index-32 edge (SND E3): the first boom write uses
 * counter $20, one past the 32-byte tables; the tables are contiguous
 * in the original image, so AUDF reads $1F22[0] = $22 and AUDC reads
 * $1EE2[32] = $1F02[0] = $40 (volume 0 - the original's first boom
 * frame is silent).  Reproduced exactly, not corrected.
 */

#include "../platform.h"          /* first: pulls <nes/nes.h> (sdcpp quirk) */
#include "../game_logic.h"
#include "nes_sound.h"

/* ---- APU register access (mos6502 absolute stores) ---- */
#define APU(a)  (*(volatile unsigned char *)(unsigned int)(a))

#define APU_DMC        0x4010u
#define APU_CTRL1      0x4000u   /* +0 pulse1, +4 pulse2 (ctrl/sweep/lo/hi) */
#define APU_STATUS     0x4015u
#define APU_FRAME      0x4017u

/* 2A03 control layout (nesdev APU page, verified against Mesen state
 * readbacks 2026-12-16):
 *   $4000/$4004 = DDLC VVVV  duty (bits 7-6: 2 = 50%), length-halt (bit 5),
 *                              constant volume (bit 4), volume (bits 3-0)
 *   $400C       = --LC VVVV  same halt/const/volume fields for noise
 * P_CTRL_BASE 0xB0 = 50% duty + halt + constant volume; N_CTRL_BASE 0x30 =
 * halt + constant volume.  Halt freezes the length counters, so no period
 * write can ever be cut short by them. */
#define P_CTRL_BASE    0xB0u
#define N_CTRL_BASE    0x30u
/* noise period index for the ch3 periodic buzz: the darkest (largest
 * period) entry of the 2A03 table - closest available rate to the
 * low POKEY burr.  Ear-tuning knob, see docs/STAGE6_SOUND.md. */
#define NOISE_IDX      0x02u

/* ---- POKEY tables (tools/sound_model.py; re-checked against the image
 * bytes by sound_model.tables_from_image(); live-verified by
 * tests/data/atari_sound_*.json) ---- */

/* $1EA2 - shot AUDF1 envelope (divider $06 -> $00, pitch rises) */
static const unsigned char shot_freq[32] = {
    0x06, 0x06, 0x06, 0x06, 0x06, 0x06, 0x06, 0x06,
    0x05, 0x05, 0x05, 0x05, 0x05, 0x05, 0x05, 0x05,
    0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04,
    0x03, 0x03, 0x02, 0x02, 0x01, 0x01, 0x00, 0x00
};
/* $1EC2 - shot AUDC1 envelope (volume 8 -> 0) */
static const unsigned char shot_ctrl[32] = {
    0x00, 0x00, 0x01, 0x01, 0x02, 0x02, 0x02, 0x03,
    0x03, 0x03, 0x04, 0x04, 0x04, 0x05, 0x05, 0x05,
    0x06, 0x06, 0x06, 0x07, 0x07, 0x07, 0x08, 0x08,
    0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08
};
/* $1F02 - boom AUDF2 envelope (divider $40 -> $5F, pitch falls) */
static const unsigned char boom_freq[32] = {
    0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47,
    0x48, 0x49, 0x4A, 0x4B, 0x4C, 0x4D, 0x4E, 0x4F,
    0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x57,
    0x58, 0x59, 0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F
};
/* $1EE2 - boom AUDC2 envelope (volume 15 -> 0) */
static const unsigned char boom_ctrl[32] = {
    0x00, 0x00, 0x01, 0x01, 0x01, 0x01, 0x01, 0x02,
    0x02, 0x02, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
    0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0C, 0x0C, 0x0D,
    0x0D, 0x0D, 0x0E, 0x0E, 0x0E, 0x0F, 0x0F, 0x0F
};
/* $1F22 - ch3 periodic volume pattern, indexed $14 & $0F */
static const unsigned char periodic3[16] = {
    0x22, 0x22, 0x23, 0x24, 0x25, 0x24, 0x23, 0x22,
    0x22, 0x22, 0x23, 0x24, 0x25, 0x24, 0x23, 0x22
};
/* title pitch tables (X = $30B2 >> 2, active half only) */
static const unsigned char mus_p1[32] = {    /* $08C1 -> voice 1 */
    0x6C, 0x6C, 0x6C, 0x6C, 0x55, 0x55, 0x48, 0x48,
    0x40, 0x40, 0x40, 0x55, 0x40, 0x40, 0x40, 0x40,
    0x35, 0x35, 0x35, 0x35, 0x2F, 0x2F, 0x48, 0x48,
    0x35, 0x35, 0x35, 0x35, 0x35, 0x35, 0x35, 0x35
};
static const unsigned char mus_p2[32] = {    /* $08E1 -> voice 2 */
    0x90, 0x90, 0x90, 0x90, 0x6C, 0x6C, 0x55, 0x55,
    0x55, 0x55, 0x55, 0x6C, 0x55, 0x55, 0x55, 0x55,
    0x48, 0x48, 0x48, 0x48, 0x39, 0x39, 0x51, 0x51,
    0x48, 0x48, 0x48, 0x48, 0x48, 0x48, 0x48, 0x48
};
static const unsigned char mus_p3[32] = {    /* $0901 -> voice 3 */
    0xAD, 0xAD, 0xAD, 0xAD, 0x90, 0x90, 0x6C, 0x6C,
    0x6C, 0x6C, 0x6C, 0x80, 0x6C, 0x6C, 0x6C, 0x6C,
    0x55, 0x55, 0x55, 0x55, 0x48, 0x48, 0x72, 0x72,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55
};
/* $0921 (voice 4) is intentionally absent - see the G4 note above. */

/* ---- conversions ---- */

/* p = 111861/f - 1 with f = 63920/(2*(A+1))  =>  3.5*(A+1) - 1 */
static unsigned pulse_period(unsigned a)
{
    unsigned p = (7u * (a + 1u) + 1u) / 2u - 1u;   /* rounds 3.5*(A+1) */
    if (p > 2047u) p = 2047u;
    return p;
}

/* T = 1789773/(32*f) - 1  =>  1.75*(A+1) - 1 */
static unsigned tri_period(unsigned a)
{
    unsigned p = (7u * (a + 1u) + 2u) / 4u - 1u;   /* rounds 1.75*(A+1) */
    if (p > 2047u) p = 2047u;
    return p;
}

/* ---- driver state (5 bytes; the APU registers are the source of truth
 * for what was last written, these only track the input-side diff) ---- */
static unsigned char prev_shot84;    /* $3084 as seen last nes_sound_step */
static unsigned char prev_boom85;    /* $3085 as seen last nes_sound_step */
static unsigned char prev_music;     /* $30B2 as seen last nes_sound_step */
static unsigned char en_mask;        /* shadow of $4015 */
static unsigned char inited;

static void pulse_write(unsigned char ch, unsigned period, unsigned char vol)
{
    if (period > 2047u) period = 2047u;
    if (period == 0u)   period = 1u;
    APU(0x4000u + 4u * (unsigned)ch) = (unsigned char)(P_CTRL_BASE | (vol & 0x0Fu));
    APU(0x4002u + 4u * (unsigned)ch) = (unsigned char)(period & 0xFFu);
    /* $4003 D2-D0 = period high bits (D7-D3 length load is irrelevant:
     * the halt bit freezes the length counter).  Note: a $4003 write also
     * restarts the pulse phase - the POKEY channels retriggered per write
     * too, so this matches the original's behaviour. */
    APU(0x4003u + 4u * (unsigned)ch) = (unsigned char)(0xF8u | ((period >> 8) & 0x07u));
}

static void tri_write(unsigned period)
{
    if (period > 2047u) period = 2047u;
    APU(0x400Au) = (unsigned char)(period & 0x07u);
    APU(0x400Bu) = (unsigned char)((period >> 3) & 0xFFu);
    /* Linear-counter control + max load: rewritten every frame while the
     * tone is present, which keeps the triangle sustained (standard
     * sustain technique; the length counter never gates it). */
    APU(0x4008u) = 0xFFu;
}

static void set_en(unsigned char mask, unsigned char force)
{
    if (mask != en_mask || force) {
        en_mask = mask;
        APU(APU_STATUS) = en_mask;
    }
}

/* INIT_SHARED ($0628) equivalent: AUDCTL + AUDC1..4 <- 0.  On the NES
 * that is volume 0 on every channel + triangle/noise disabled.  Trigger
 * detection lives in nes_sound_step (the port has no INIT call site on
 * the NES side; gs_init_attract/gs_init_game both Zero the sound state
 * bytes first, so re-syncing the diff trackers here is exact). */
static void sound_init_mute(void)
{
    APU(0x4000u) = P_CTRL_BASE;        /* pulse 1 volume 0 */
    APU(0x4004u) = P_CTRL_BASE;        /* pulse 2 volume 0 (ctrl is $4004,
                                        * not $4001 - that is the sweep reg) */
    APU(0x400Cu) = N_CTRL_BASE;        /* noise volume 0 */
    set_en(0x03u, 0);                  /* pulses stay enabled (silent),
                                        * triangle + noise off */
    prev_shot84 = sw_st[ST_SFX_SHOT];
    prev_boom85 = sw_st[ST_SFX_BOOM];
    prev_music  = sw_st[0xB2];
}

void nes_sound_boot(void)
{
    APU(APU_DMC)   = 0x80u;    /* DMC off, IRQ inhibit */
    APU(APU_STATUS)= 0x00u;    /* all channels off, counters reset */
    APU(APU_FRAME) = 0x40u;    /* frame counter: IRQ inhibit (Stage 6 brief) */
    APU(0x4000u) = P_CTRL_BASE;        /* pulse 1: 50% duty, halt, const vol 0 */
    APU(0x4001u) = 0x00u;              /* pulse 1 sweep off */
    APU(0x4002u) = 0x01u;
    APU(0x4003u) = 0xF8u;      /* length load index 31 (halt freezes it) */
    APU(0x4004u) = P_CTRL_BASE;        /* pulse 2 control register */
    APU(0x4005u) = 0x00u;              /* pulse 2 sweep off */
    APU(0x4006u) = 0x01u;
    APU(0x4007u) = 0xF8u;
    APU(0x4008u) = 0x00u;
    APU(0x400Au) = 0x00u;
    APU(0x400Bu) = 0x00u;
    APU(0x400Cu) = N_CTRL_BASE;
    APU(0x400Eu) = NOISE_IDX;
    APU(0x400Fu) = 0xF8u;      /* noise length load (halt freezes it) */
    en_mask = 0x03u;           /* pulses enabled but at volume 0 */
    APU(APU_STATUS) = en_mask;
    prev_shot84 = 0;
    prev_boom85 = 0;
    prev_music  = 0;
    inited = 1;
}

void nes_sound_step(void)
{
    unsigned char mode;
    unsigned char f14;
    unsigned char cur, cur2;
    unsigned char en;

    if (!inited) nes_sound_boot();

    mode = sw_os[OS_MODE];
    f14  = (unsigned char)game_frames;   /* == the port's $14 this frame */

    /* INIT-shared mute equivalents (SND E6).  The two NES-observable init
     * paths: the START frame (game_start_edge is still set - the input
     * sampler re-arms it next frame) and the attract-timeout re-init
     * frame (the countdown wrapped $01xx -> hi byte just became $7F with
     * lo $FF, the one frame gs_init_attract() runs on). */
    if (game_start_edge ||
        (sw_os[OS_TOUT_LO + 1] == 0x7Fu && sw_os[OS_TOUT_LO] == 0xFFu)) {
        sound_init_mute();
    }

    if (mode == 1) {
        /* ---- attract: title tune, edge-triggered on $30B2 ---- */
        unsigned char step = sw_st[0xB2];
        en = 0x03u;                       /* noise never sounds in attract */
        if (step != prev_music) {
            prev_music = step;
            if (step >= 0x80u) {
                /* silent half of the 128/128 block: mute v1/v2/v3 */
                APU(0x4000u) = P_CTRL_BASE;
                APU(0x4004u) = P_CTRL_BASE;
            } else {
                unsigned idx = (unsigned)(step >> 2) & 31u;
                pulse_write(0, pulse_period(mus_p1[idx]), 6);  /* AUDC1 $A6 */
                pulse_write(1, pulse_period(mus_p2[idx]), 4);  /* AUDC2 $A4 */
                tri_write(tri_period(mus_p3[idx]));            /* AUDC3 $A4 */
                en |= 0x04u;
            }
        }
        set_en(en, 0);
        return;
    }

    /* ---- play ---- */

    /* SFX envelopes: odd-$14 frames only, keyed on the counter change
     * (pre-decrement index = current value + 1; see file header). */
    if (f14 & 1u) {
        cur = sw_st[ST_SFX_SHOT];
        if (cur != prev_shot84) {
            unsigned idx = (unsigned)((unsigned)cur + 1u) & 31u;
            pulse_write(0, pulse_period(shot_freq[idx]),
                        (unsigned char)(shot_ctrl[idx] & 0x0Fu));
        }
        cur2 = sw_st[ST_SFX_BOOM];
        if (cur2 != prev_boom85) {
            unsigned pre = (unsigned)cur2 + 1u;
            unsigned char freq, ctrl;
            if (pre >= 32u) {            /* index-32 table edge (SND E3) */
                freq = 0x22u;           /* $1F02[32] = $1F22[0] */
                ctrl = 0x40u;           /* $1EE2[32] = $1F02[0] (vol 0) */
            } else {
                freq = boom_freq[pre];
                ctrl = boom_ctrl[pre];
            }
            pulse_write(1, pulse_period(freq),
                        (unsigned char)(ctrl & 0x0Fu));
        }
    }
    prev_shot84 = sw_st[ST_SFX_SHOT];
    prev_boom85 = sw_st[ST_SFX_BOOM];

    /* ch3: periodic noise while a type-5/6 target lives ($0F1E block).
     * The $22..$25 volume pattern is carried faithfully; the POKEY bit
     * rate has no exact 2A03 equivalent (darkest noise index, above). */
    if (gs_sound_ch3) {
        APU(0x400Cu) = (unsigned char)(N_CTRL_BASE |
                      (periodic3[f14 & 0x0Fu] & 0x0Fu));
    } else {
        APU(0x400Cu) = N_CTRL_BASE;
    }

    /* ch4: presence tone while slot-1 type 7 lives ($0F4A block).
     * Triangle carries the exact $60 divider pitch; the $A6..$A1 volume
     * descent has no triangle equivalent (fixed amplitude - G4 note). */
    en = 0x03u;
    if (gs_sound_ch4) {
        tri_write(tri_period(0x60u));
        en |= 0x04u;
    }
    if (gs_sound_ch3) en |= 0x08u;   /* halt bit in $400C holds the length */
    set_en(en, 0);
}