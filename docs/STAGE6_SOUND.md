# Stage 6 — Sound: POKEY → 2A03 (REWRITTEN 2026-12-16)

Status: **rewritten from the real POKEY captures after the user's "sound is very
off" report.** The old Stage 6 was self-validating: its test compared the APU
against the same C tables the driver was written from and never looked at the
Atari's real registers. This version is verified against the live Altirra POKEY
captures (`tests/data/atari_sound_*.json`, inventory `docs/atari_sound_inventory.md`)
and against the port's real APU state in Mesen, driven by the same real inputs.

The final listen is the user's; no audible-result claim here is more than
hypothesis until then (marked **[H]**).

## 0b. USER LISTEN ROUND 2 (2026-12-17, "listen2"): the audible-path bugs

The user ran the 8555A55E build and reported (1) the title is "jagged instead of
smooth waves - it seems like notes are rapidly retriggered" (pitch fine) and
(2) "there is no sound in gameplay (apart from super-sub which is fine)".
The register-image gate below passed with **0 mismatches** on that build: both
reports were real **audible-path** bugs, not POKEY-decode errors. They were
found and fixed on the real APU state / real register-write stream (MesenCE-MCP
Lua), and the harness now checks the audible path (status: agent-verified;
**the user's ears remain the final gate**).

### Root causes (verified on real Mesen state and write stream)

1. **The noise length counter was never loaded -> the whole noise channel was
   silent** (title bass + shot + boom + ch3; the pulse-1 type-7 tone and the
   pulses/triangle kept working because their length counters were loaded by
   `$4003`/`$4007` writes while enabled).
   - `nes_sound_boot()` wrote `$400F=$F8` while the noise channel was still
     disabled in `$4015` (a length load is ignored then), and enabling a
     channel through `$4015` does **not** load its length counter; the driver
     never wrote `$400F` again. NESdev APU_Length_Counter/APU_Noise: a zero
     length counter silences the channel even with the halt flag set.
   - Real state in attract (8555A55E): `apu.noise.envelope.volume = 15`,
     `apu.noise.envelope.lengthCounter.counter = 0`,
     `apu.noise.timer.period = 127` (short mode) -> the bass was silent.
   - Real state in play: 213 sampled frames with the noise envelope volume > 0
     (shot 8->0 / boom 15->0 register images) and **all** with noise length 0,
     while `pulse1/2 lengthCounter = 30`.
   - New harness counts: old ROM title **468/468** active frames with noise
     length 0; old ROM play **794** frames with a noise/ch4 voice expected and
     the noise channel silent.
   - **Fix:** `nes_sound_boot()` enables `$4015 = $0B` and then writes
     `$400F = $F8` (length index 31; halt is set in `$400C`, so the length
     counter stays loaded and the channel stays enabled).

2. **Pulse retriggering on every music step.** `pulse_write()` wrote
   `$4000`, `$4002`, `$4003` (resp. `$4004/6/7`) on every title step, and
   `tri_set()` rewrote `$400A/$400B/$4008` every frame. A `$4003/$4007` write
   **resets the pulse sequencer index** (NESdev APU_Pulse: "Writing to this
   register also resets the sequencer index (i.e., the pulse phase) to the
   first value, restart envelope"), so both square voices restarted their
   phase 20 times a second, even on repeated notes - the "jagged, rapidly
   retriggered" title. (Triangle writes do not reset its sequencer; the
   per-frame triangle writes were redundant churn.)
   - Real write stream on 8555A55E (113.4 frames captured before the 4 KB
     probe buffer filled): **75 `$4003/$4007` writes, all while the channel was
     sounding, 73 of them with unchanged upper period bits** (pure
     retriggers), 5.64 writes/frame, triangle rewritten 339x (2.99/frame).
   - **Fix:** the driver keeps a shadow of every APU register it owns
     (`pulse_ctrl/pulse_lo/pulse_hi`, `tri_lo/tri_hi`, `nz_per/nz_vol`, ...)
     and writes a register only when its value changes. `$4003/$4007` is
     written only when the period's upper 3 bits change or after a mute
     invalidated the shadows; the pulses stay enabled with halt set through
     the title's silent block (no `$4015` pulse off), so notes resume without
     a retrigger. The triangle is written only when its note/period changes.
     Play writes only changed registers too (ch4/ch3/noise).
   - New write stream on the fixed build: 5 retriggers while sounding in
     252.3 frames (entirely the necessary upper-period-bit changes; **0
     avoidable**), 0.43 writes/frame, triangle 6 writes (0.02/frame).

3. Driver-rewrite bug caught during bring-up (never in a delivered build):
   the first version stored the APU base as an 8-bit value, truncating
   `$4000 + 4*ch`; SDCC generated `asl/asl` with no `$4000` high byte, so pulse
   writes went to `$0000-$0007` and the pulses stayed at volume 0. Fixed with a
   16-bit base; the old register gate would also have caught it.

### What changed in the driver (`src/nes/nes_sound.c`)

- Boot: `$4015` enable, then `$400F=$F8` (noise length). `set_en()` is only
  the `$4015` shadow write now.
- Title: `pulse_note()` / `tri_note()` / `noise_set()` write only changed
  registers. `$4000/$4004` (volume 10/0), `$4008=$FF` and `$400B` (length 31)
  are written once per note/enable, not per step/frame. `$4002/$4006/$400A`
  are written on pitch changes; `$4003/$4007` only on upper-period changes
  (or after a mute). `$400E/$400C` on noise period/volume changes.
- Play: same minimal-write rule for the ch4 pulse-1 tone, the shared noise
  voice and the envelope latches; the SFX latch logic and priorities are
  unchanged. `shot_freq`+`shot_noise` were folded into one precomputed
  32-byte `shot_nidx_tab`; `periodic3` stores 8 bytes (the table is the same
  8 values twice); the unused `boom_freq` copy was dropped (the driver was
  +50 bytes net; the fixed bank has ~60 bytes of headroom in this build).
- Unchanged: 4-voice mapping (triangle = voice 1, pulses = voices 2/3,
  short-mode noise = voice 4 bass), 15/6 volume scaling, play noise
  priorities, SFX pre-decrement indexing and capture timing.

### Audible render verification (new, in `tests/nes_sound.mjs`)

- A software 2A03 renderer (NESdev APU_Pulse / APU_Triangle / APU_Noise /
  APU_Mixer: duty sequencer with the decrementing index and lookup table,
  timers, length counters, halt, short-mode 15-bit LFSR, non-linear pulse+TND
  mixer, 90 Hz first-order HP + 14 kHz first-order LP) is driven by the
  **real APU register-write stream** captured from Mesen through Lua memory
  callbacks (`$4000-$4013/$4015/$4017`, cycle-timestamped, into CHR-RAM; the
  sprite table `$0000-$0FFF` is not rewritten after the boot upload, and the
  title uses no CHR uploads at all; the play capture records no snapshots
  because `$1000+` is the background table rewritten at scene switch).
- **Renderer validation**: paused frame steps with fresh `getState()` reads
  run under **both the fixed and the pre-fix ROM: 13/13 frame states match
  Mesen exactly** (pulse dutyPos/timer/volume/length, triangle
  sequence/timer/linear/length, noise shift/timer/mode/volume/length), so the
  renderer's phase model and the stream timestamps are cycle-exact.
  (Mesen's endFrame-callback state export shows the running counters ~50
  cycles/frame ahead of the cycle count in live runs; that export is not used
  for phase validation. The renderer assumes constant-volume, halted-length
  operation, which the streams satisfy.)
- **Rendered RMS (raw channel output before the mixer, 44.1 kHz)**
  - title: fixed build pulse1 7.07, pulse2 7.07, triangle 8.80,
    **noise/bass 6.93** (audible); pre-fix 8555A55E noise **0.000** (silent);
    baseline 3311D041 noise 0.000.
  - play: fixed build **noise 6.57** over 296,064 non-zero samples (241
    writes / 1020 frames, noise length 30); pre-fix noise **0.000** over 0
    non-zero samples (213 `$400C` writes, length 0).
  - WAV renders of the real write streams are written next to the traces:
    `shots/gates/sound_finish/audio_{title,play}_<tag>.wav` (mixer output,
    not Mesen's speaker capture).
- **Harness checks added** (all fail on the pre-fix ROM / baseline and pass on
  the fixed build):
  - title audibility on real APU state: every active frame has all four
    channels enabled, length counters loaded (noise bass included) and
    volume > 0; silent half still silent;
  - title write stream: 0 avoidable pulse retriggers, retrigger rate
    <= 0.04/frame, <= 1.0 writes/frame, triangle not rewritten per frame;
  - title audible render: all four channel RMS > 1;
  - play audibility on real APU state: every frame with an expected non-zero
    noise/ch4 voice has the channel enabled with length > 0;
  - play audible render: noise RMS > 0.5, noise length loaded at stream start,
    > 10 noise control writes;
  - renderer validation 13/13.

### Results (fixed build, SHA-256 `0B93BEFCB1EF0D1E308DE34945A9481C61A6BB54A7B03F2B6BA2997940BC38CC`)

```
python tools/sound_validate.py --captures   -> verdict: PASS (0 mismatches; 1710/1710 SFX, 335/335 title steps, ...)
python tools/sound_validate.py              -> 88,284 sound-state bytes, 0 mismatches, exit 0
node tests/nes_sound.mjs (tag listen2_after2):
  PASS renderer validation 13/13 states (4 writes)
  PASS title reference; PASS title tune 848 frames 0 mismatches
  PASS title audibility (real APU state): 466 active frames, 0 silent voices
  PASS title retrigger: 5 sounding retriggers in 252.3 frames, 0 avoidable, 0.43 writes/frame, triangle 6 writes
  PASS title audible render: RMS p1 7.07, p2 7.07, tri 8.80, noise 6.93
  PASS play reference; PASS START mute; PASS play SFX/tone 1112 frames 0 mismatches
  PASS play audibility: 1112 frames expected, 0 silent
  PASS ch3/ch4 supplement; PASS play audible render: noise RMS 6.57 (296,064 non-zero samples)
  PASS pulse encoding; SOUND PASS
```

**Negative controls**

```
pre-fix 8555A55E (the build the user heard; tag listen2_pre_fix): SOUND FAIL (6)
  PASS renderer validation 13/13 (68 writes); PASS title register-image gate 850 frames / 0 mismatches
  FAIL title audibility: 468 active frames, 468 with noise length 0
  FAIL title retrigger: 75 sounding retriggers / 73 avoidable in 113.4 frames (0.661/frame)
  FAIL title churn: 5.64 writes/frame, triangle 339 writes (2.99/frame)
  FAIL title render: noise RMS 0.000
  PASS play register gate 1112 frames / 0 mismatches
  FAIL play audibility: 794 frames expected with the noise channel silent
  FAIL play render: noise RMS 0.00, 0 non-zero samples (213 $400C writes, length 0)
baseline 3311D041 (tag listen2_baseline): SOUND FAIL (9)
  title register-image gate 1808 mismatches, play 479 mismatches (old decode/mapping),
  title audibility 467/467 silent voices, retrigger 117 (112 avoidable, 0.335/frame),
  play noise RMS 0.00; renderer validation 9/13 (the old driver's dense note writes
  collide at a paused-cycle boundary; not relevant to the fixed builds).
```

Evidence: `shots/gates/sound_finish/{nes_apu_*,mismatch_*,apu_stream_*,apu_render_*,
renderer_validation_*,sound_gate_summary_*,audio_*}.{json,wav}` with tags
`listen2_after2`, `listen2_pre_fix`, `listen2_baseline`; scratch captures and
logs in `lead_probe_out/sound2/` (`stream_*.json`, `valid2_title.json`,
`test_listen2_*.txt`, `build_*_listen2.txt`).

### Residual approximations (2026-12-17)

1. **Title voice 4 (bass) is still short-mode noise, not a pure tone.** The
   five POKEY bass pitches collapse to three NES short-noise pitches
   (124.8/146.6/164.7/183.7/220.4 Hz -> 120.3/150.4/200.5 Hz, up to ~9% off)
   and the 93-step LFSR timbre has strong harmonics (spectral peaks at 4x/14x
   the fundamental) even though the repetition pitch is the intended one.
   A clean 4th tone was evaluated again (DMC/PCM bass): the APU DMC sample
   address range is `$C000-$FFFF`, i.e. the fixed bank, which has only ~60
   bytes free in this build; DMC loop lengths are 16L+1 bytes (coarse pitch),
   and a 5-pitch x 8-volume sample set needs >1 KB even with one-period loops,
   plus per-step sample switching that would itself cause retrigger clicks.
   **Not feasible without freeing >1 KB of fixed-bank ROM (out of this task's
   file ownership); documented, not attempted.** [H] the user may still find
   the bass buzzy.
2. Triangle timbre (32-step triangle, no volume), 15/6 volume scaling for
   voices 2/3/bass (bass 7..0 -> 15,15,13,10,8,5,3,0; top two levels
   collapse), play noise multiplexing (boom > shot > ch3; overlaps dropped),
   ch3 short-mode buzz at 1762 Hz bit clock (POKEY 5-bit poly at 1420 Hz; the
   93-step repetition is 18.9 Hz vs POKEY's ~45.8 Hz), console-hold mute and
   held-START repeated INIT remain as documented in §4 above.
3. High-bit pulse retriggers: notes whose period upper 3 bits change still
   reset the pulse phase (there is no other way to write the upper bits). On
   the fixed title ~5 such writes per 250 frames (~0.02/frame, all note
   changes across a $100 boundary), versus 20/s before.
4. The audible renderer is a software 2A03 model driven by the real write
   stream (validated 13/13 against Mesen's APU state); it is not a recording
   of Mesen's analog output, and no human has listened to the WAVs yet.

## 0c. USER LISTEN ROUND 3 (2026-12-17, "listen3"): title bass is now a clean pulse wave

User feedback on the round-2 ROM (4D981DD5): "There are two layers of the tune.
Main continues chords and underlying plunks. Those plunks are wrong. Should be
regular sine wave but are some sort of noise." (Title pitch confirmed fine
earlier.) The "plunks" are POKEY title voice 4 = the bass. Round 2 rendered it
on the NES noise channel in 93-step short mode; that timbre is rejected.
Directive: keep it simple - a pulse wave for the bass, keep the tune and pitch,
no retrigger regression.

### Real voice activity (verified from `tests/data/atari_sound_title_attract.json`)

- 4 POKEY voices sound on **112/128 active steps**, 3 on the other 16
  (step&7==7: AUDC4 volume 0). The three upper voices are always distinct and
  always on (AUDC1 $A6 vol 6, AUDC2/3 $A4 vol 4); voice 2 doubles the bass
  pitch on 8 steps. So 4 voices overlap 7/8 of the active tune.
- Voice 1 293.2-665.8 Hz (AUDF $2F..$6C), voice 2 220.4-551.0 Hz, voice 3
  183.7-437.8 Hz, bass 124.8-220.4 Hz (AUDF4 $D9,$90,$FF,$AD,$C1).
- Bass = 16 eight-step notes of ONE pitch each (0.4 s), volume 7,6,5,4,3,2,1,0
  per step (3 frames), pitch changes every 4 steps; pattern X pairs.
- POKEY voice 4 is distortion 101 = a pure 50% square tone, not a sine.

### Implemented mapping (round 3; `src/nes/nes_sound.c`)

| 2A03 | title voice | realisation |
|---|---|---|
| pulse 1 | **voice 4 bass** | 50% duty square, `pulse_period(AUDF4)` (real POKEY pitch), volume `vol6(v4)` (7→0 exact, 15/15/13/10/8/5/3/0) |
| pulse 2 | voice 3 | unchanged (real AUDF3 pitch, vol 10) |
| triangle | voice 1 | unchanged (real AUDF1 pitch, fixed full) |
| noise | - | silent in the title |
| - | voice 2 | **folded** (not played) |

Why the fold: the 2A03 has only 2 pulses + triangle for clean tones and all
three upper voices overlap, so one upper voice cannot stay when the bass takes
a pulse. Voice 2 (middle harmony, `$08E1`) is dropped; voice 1 (melody) and
voice 3 (lower harmony) stay. DMC as the 4th clean voice was evaluated and
rejected: 1-bit delta loops at the quiet POKEY vol-4 level have ~-20 dB SNR
(quantisation noise), pitch changes can only land at the sample loop end
(23-54 ms late for accurate loops), and DMC samples/loops would consume most of
the fixed bank's free space (~1.5 KB after `_XINIT`). The triangle was not used
for the bass because it has no volume control: the 7→0 pluck envelope is part
of the sound, and the POKEY voice is a square anyway.

### Verification (tag listen3; built working tree incl. parallel gameplay-3 edits; lead rebuilds)

```
node tests/nes_sound.mjs (tag listen3), ROM SHA-256 3B9A7DF8A5F61B075B7E88BBBE3FA866362AC4318949B6369B70D35171D5C7DF
  PASS renderer validation 13/13
  PASS title tune vs real POKEY: 850 frames compared, 0 mismatches (pulse1=AUDF4 bass, pulse2=voice3, triangle=voice1, noise silent)
  PASS title audibility (real APU state): 468 active frames, 0 silent expected voices
  PASS retrigger: 8 sounding retriggers in 252.3 frames, 0 avoidable (bass crosses the 256-period boundary; old limit relaxed from 7 to 11, avoidable==0 kept), 0.42 writes/frame, triangle 6 writes
  PASS audible render: RMS pulse1(bass) 7.055, pulse2 7.073, triangle 8.803, noise 0.000; mix RMS 0.0967
  PASS bass tonality: pulse1, 64 constant-pitch/volume segments, HNR (harmonics 1..6) median +7.70 dB, min +7.66, max +7.73
  PASS play gate 1112 frames, 0 mismatches; play noise RMS 6.445; SOUND PASS
python tools/sound_validate.py --captures -> verdict: PASS (0 mismatches)
python tools/sound_validate.py          -> state validation, exit 0
node tests/nes_pacing.mjs               -> PACING PASS (300/300/300/150/150, all deltas 1)
```

Renderer fix found while adding the tonality check: the embedded 2A03
renderer did not update the pulse timer reload when `$4002/$4003` changed the
period (`c.tper` stayed at the header value), so rendered pulse pitch changes
were ignored after the first note. It now sets `tper = 2*(realPeriod+1)-1` on
every period write; renderer validation is still 13/13. Round-2 title WAVs had
wrong pulse pitches after the first pitch change; `audio_title_listen3.wav`
is the first correctly pitched render.

**Negative control** (round-2 ROM `lead_probe_out/lead_verify2/final2.nes`,
tag listen3_round2_neg): SOUND FAIL (4): title mapping 868 mismatches
(pulse1 461, noise 407); title audibility 407/467 frames with a silent
expected voice (noise expected by the new gate); audible render noise 6.93
(not silent); bass tonality channel=noise, HNR median -6.66 dB (min -7.24,
max -5.47) - the tonality check FAILS the old noise-bass mapping as required.
All play checks still pass on the old ROM (play mapping unchanged).

Evidence: `shots/gates/sound_finish/{audio_title_listen3.wav,
bass_tonality_title_listen3.json, apu_stream_title_listen3.json,
apu_render_title_listen3.json, nes_apu_title_attract_listen3.json,
mismatch_title_attract_listen3.json, sound_gate_summary_listen3.json,
*_listen3_round2_neg.*}`, log `lead_probe_out/sound3/test_listen3b.txt`,
snapshot `lead_probe_out/sound3/seawolf2_listen3.{nes,noi,map}`.
**User listen pending; the audible result is [H].** Residual: title voice 2
folded (chords now 2 upper voices + bass); voices 2/3/bass scaled 15/6;
title bass is a 50% square, not a sine (the POKEY original is a 50% square).

## 0. What was actually wrong (verified)

Each item below was measured, not inferred:

1. **Wrong distortion decode of ch1/ch2 (the big one).** `AUDC` bits 7-5 are
   the distortion selector (Mapping the Atari / Altirra Hardware Reference):
   - `000` (`$00..$0F`) = **5-bit poly then 17-bit poly = noise**
   - `001`/`011` = 5-bit poly only (a low buzz)
   - `010` = poly 5+4, `100` = 17-bit poly, `110` = 4-bit poly
   - `101` and `111` = **no poly = pure tone**
   - bits 3-0 = 4-bit volume; bit 4 (volume-only) is never written by the game.
   The shot envelope (`$1EC2`) writes `$00..$08` and the explosion envelope
   (`$1EE2`) `$00..$0F`, i.e. **distortion 000 noise**, not "undistorted
   divider/square wave" as the old Stage 6 claimed. The old driver put ch1/ch2
   on the pulse channels as square-wave sweeps ("zap"/"boom" tones). They are
   noise sweeps. **Verified** from the AUDC bytes in the live captures
   (`play_fire`: 267 shot writes, 92 boom writes) and the hardware decode.
2. **Triangle period register split was wrong.** The old `tri_write` wrote
   `period & 7` to `$400A` and `period >> 3` to `$400B` (the pulse split),
   giving NES period `0x600 = 1536` where the correct 11-bit triangle period
   was `304` — title voice 3 played about 5x too low. **Verified** in real
   Mesen APU state on the old ROM: `apu.triangle.timer.period = 1536` while the
   converted AUDF `$AD` needs `304` (and the old test only checked the
   sequencer/linear counter, so it never saw the pitch).
3. **Triangle gated off after every music step.** On a non-step attract frame
   the old driver rebuilt `en = 0x03` and wrote `$4015 = $03`, clearing the
   triangle's enable bit; the next step re-enabled it. Voice 3 was on for
   about one frame in three (hard clicks). **Verified** in the old ROM's real
   APU write trace (`$4015=$07` on the step frame, `$4015=$03` two frames
   later).
4. **ch3 noise rate was the opposite of its comment.** `NOISE_IDX 2` is the
   2A03 table value 16 = 111.9 kHz (the *second fastest* setting), not the
   "darkest". POKEY ch3 (`AUDC $22..$25`, distortion 001 = 5-bit poly) runs at
   `63920/($2C+1) = 1420 Hz`. The old ch3 was a near-ultrasonic hiss.
   **Verified** from the POKEY AUDF3 = `$2C` in every capture and the NES noise
   period table.
5. **Title voice 4 is the bass, not a high line.** AUDF4 values `$90..$FF`
   give 125-220 Hz and AUDC4 cycles `$A7..$A0` (volume 7→0). The old Stage 6
   called it a "3.5-6 kHz tonal line" and dropped it. **Verified** from the
   captured title pitch table (`$0921`) and AUDC4 cycle. Dropping it removed
   the title's bass line and its 7→0 volume cycle.
6. **ch4 (type-7) lost its volume fade and the pulses were wasted.** The old
   driver put ch4 on the triangle at fixed amplitude, so the exact `$A6..$A1`
   fade (one step every 4 frames) was lost, while the two pulse channels were
   occupied by the wrongly-assigned shot/boom. **Verified** from the type-7
   window's AUDC4 pattern.
7. **Title balance was wrong.** Voice 3 (POKEY volume 4) sat on the
   volume-less triangle at full level while the pulses played volumes 6/4, so
   the triangle dominated the tune by roughly 3.7x in the NES mixer (and the
   real voice 4 was missing). **Verified** by the old trace's pulse volumes
   6/4 vs triangle full.
8. **Attract re-init mute never fired.** The old condition was
   `tout hi == $7F && lo == $FF` read after `game_frame()`, but
   `gs_init_attract()` resets the timeout to `$8F00` in that same frame, so the
   test could never be true. **Verified** in `src/game_state.c` /
   `src/game.c`. START silence worked.
9. **Test was self-validating and loop-rate masked.** It compared APU state
   with C tables derived from the same model, never with the POKEY captures,
   and it did not check triangle pitch. Separately, the main loop was running
   at ~30 Hz (fixed by the display/gameplay work); the sound driver is now
   stepped once per **game frame** and ignores duplicate display frames, so
   the comparison is per game frame. The final gate was run on the 60 Hz ROM
   (verified: 822 game frames in 13.6 s).

The old `sound_model.py` also indexed the SFX envelope tables **post**-decrement;
the live captures prove **pre**-decrement (that fix was already in the sound
inventory; the model and validator are now fixed too, see §6).

## 1. Corrected live-capture facts (verified)

All from `tests/data/atari_sound_*.json` (6 scenarios, 5,283 captured frames;
`tools/sound_validate.py --captures`).

| fact | verified value | evidence |
|---|---|---|
| title steps | one per **3** frames (`$30B2++`), 333 steps in 1000 frames | `title_attract`; cadence `{3:332}` |
| title blocks | steps `$00-$7F` active, `$80-$FF` silent; every active step writes **4 pitch + 4 control** bytes in order `0,2,4,6,1,3,5,7` | capture `w` lists; 128/128 steps seen |
| title control bytes | `AUDC1=$A6`, `AUDC2=$A4`, `AUDC3=$A4`, `AUDC4=$A0|($30B2&7)^$A7` (vol 7..0) | 333/333 steps match `music_writes()` |
| title pitch voices | voice 1 `$08C1`, voice 2 `$08E1`, voice 3 `$0901`, voice 4 `$0921` (bass, AUDF `$90..$FF`) | snapshots |
| SFX index | **PRE**-decrement counter: first shot pre `$1F` → `AUDF1=$00`, `AUDC1=$08`; first boom pre `$20` → edge `AUDF2=$22`, `AUDC2=$40` (vol 0) | 1710/1710 SFX writes match pre-dec; old post-dec rule matches only 628/1710 |
| SFX order | shot: `AUDC1` (`$D201`) then `AUDF1` (`$D200`); boom: `AUDF2` (`$D202`) then `AUDC2` (`$D203`) | capture `w` order |
| SFX frame parity | all writes on odd `$14` frames (one every 2 frames) | capture frame parity |
| ch3 | every play VBI writes `AUDC3`; while a type-5/6 target lives also `AUDF3=$2C` first, so order `AUDF3,AUDC3`; values `$1F22[$14&$0F]` = `22 22 23 24 25 24 23 22`×2 | 911/911 play_fire frames; 461/461 play_idle |
| ch4 | while slot-1 type 7 lives writes `AUDF4=$60` then `AUDC4=$1F32[($14>>2)&$0F]`; else `AUDC4=0` (no AUDF4 write) | type7_window |
| `$14` phase | captures pin `$14 = frame + 58 (mod 64)`: ch3 candidates `[2,10]`, ch4 `[58]`; the old "`$14` = frame index" assumption mismatches ch3/ch4 on 1555 frames | `--captures` |
| INIT | two consecutive INIT mute events per play entry (`f0,f2` or `f28,f30`): `AUDCTL$00, AUDC1-4$00`; `$D20F=$03` on the **next** captured frame (`f1,f3`), i.e. the full 6-write sequence split across the frame boundary | all play scenarios; `irq_frames = init_frames+1` |
| console hold | 39/39 held frames write `AUDC1-4=0` in order `1,3,5,7` (the old `HOLD_POKEY_WRITES`) | `console_hold` f44-f82 |
| snapshot self-check | snapshot = previous snapshot + that frame's writes on every frame of all 6 scenarios (0 mismatches); first title state = `$A6/$A4/$A4/$A7` with AUDF `$6C/$90/$AD/$D9` | 5,283/5,283 frames |

The earlier "noise vs distortion" paragraph in `docs/atari_sound_inventory.md`
§0 and the 2A03 mapping table in §5 are superseded by this; `docs/ATARI_RE_SPEC.md`
§7 and `docs/atari_models.md` §4e still contain the old "AUDC 000 = square"
wording (not edited here, file ownership) — this document and the inventory are
the corrected reference.

## 2. New channel allocation (the G4 design)

4 POKEY voices vs 2 pulses + triangle + noise; in play up to three POKEY noise
voices plus one tone.

| NES channel | attract (title tune) | play |
|---|---|---|
| pulse 1 | voice 2 (`AUDC2=$A4`, vol 4) | ch4 type-7 pure tone (`AUDC4=$A6..$A1`, exact fade) |
| pulse 2 | voice 3 (`AUDC3=$A4`, vol 4) | silent |
| triangle | voice 1 (`AUDC1=$A6`, vol 6) | silent |
| noise | voice 4, **bass** (`AUDC4=$A7..$A0`), short-LFSR mode | ch2 boom **>** ch1 shot **>** ch3 buzz |

### Attract (title)

- **voice 1 → triangle**, period `tri(AUDF1)` exact; the triangle is the
  reference level (POKEY volume 6) and is kept alive by rewriting `$4008=$FF`,
  `$400A`/`$400B` (length index 31, period high bits) every game frame. The
  channel is enabled in `$4015` **before** the `$400B` length load (the NES only
  loads the length counter from `$400B` while the channel is enabled — the old
  code cleared the length on the silent block and left a one-frame hole).
- **voice 2 → pulse 1**, **voice 3 → pulse 2**, periods exact; volumes scaled
  `15/6 × POKEY vol` → POKEY 4 becomes **10** (the triangle cannot be made
  quieter; scaling up the pulses preserves the 6:4:4 balance). 50% duty.
- **voice 4 → noise**, short-LFSR (93-step) mode at the timer period whose
  93-step fundamental `1789773/(93·PERIOD[i])` is the nearest to the POKEY bass
  tone `63920/(2(AUDF4+1))`; volume scaled `7..0 → 15..0` (same 15/6 scaling,
  clamped). The 32-entry mapped table lives in `nes_sound.c` (`mus_p4_noise`).
- Silent steps (`$30B2>=80`) mute both pulses and the noise and clear the
  triangle enable (`AUDC1-4=0` in the original).

### Play

- **Shot ch1 / boom ch2** are noise (verified distortion 000). The noise
  channel is shared by current audible volume: **ch2 (15→0) > ch1 (8→0) >
  ch3 (2..5)**. The register images the Atari would hold (the envelope table
  values at the pre-decrement index, latched on odd `$14` frames) decide which
  voice is audible; the inaudible voices continue their envelopes internally.
- Noise rate mapping (`63920/(AUDF+1)` → nearest 2A03 `1789773/PERIOD[i]`):
  - **shot** AUDF 0..6: index `8,7,6,6,5,4,3` (AUDF 6 → 8860 Hz, 5 → 11186,
    4 → 13983, 3 → 13983, 2 → 18643, 1 → 27965, 0 → 55930 Hz), long LFSR.
  - **boom** AUDF `$40..$5F` (983..666 Hz): index **14** (880 Hz) throughout;
    the inaudible index-32 edge AUDF `$22` → 13. Long LFSR.
  - **ch3** AUDF `$2C` (1420 Hz): index **13** (1762 Hz), **short** LFSR (a
    periodic 5-bit-poly-like buzz). Volumes 1:1 with the POKEY low nibble.
- **ch4 type-7** → **pulse 1**: exact period `pulse($60)=339` (329.0 Hz vs
  POKEY 329.5 Hz) and exact volume fade `$A6..$A1` (6..1) every 4 frames.
- **INIT / silence**: `game_start_edge` (START / restart), a mode change, and
  the attract-timeout re-init (music step reset to 0 non-sequentially, or the
  timeout re-armed to `$8F00` from the `$01-$7F` window) mute all four
  channels/volumes. The port does not reproduce the Atari's held-START repeated
  INIT (game logic uses an edge).

## 3. Conversion formulas

With `AUDCTL=$00` (the game writes it once at INIT), the POKEY runs all four
channels from the ~64 kHz clock (1.7897725 MHz / 28 = 63920.45 Hz; 63920 used):

```
pure tone      f = 63920 / (2 * (AUDF + 1))
noise clock    r = 63920 / (AUDF + 1)                       (bit rate)
2A03 pulse     f = 1789773 / (16 * (P + 1))     P = 111861/f - 1
2A03 triangle  f = 1789773 / (32 * (T + 1))     T = 1789773/(32f) - 1
2A03 noise     r = 1789773 / PERIOD[idx]        PERIOD = 4,8,16,32,64,96,128,
                                                         160,202,254,380,508,
                                                         762,1016,2034,4068
```

Integer forms used in `nes_sound.c` (same as the old driver's pitch math, which
was *not* the problem):

```
pulse P = (7*(AUDF+1) + 1)/2 - 1      (= round-ish 3.5*(AUDF+1) - 1)
triangle T = (7*(AUDF+1) + 2)/4 - 1   (= round-ish 1.75*(AUDF+1) - 1)
```

Volume conversion:
- play: **1:1** with the POKEY low nibble (shot 8→0, boom 15→0, ch3 2..5,
  ch4 6..1).
- attract: the triangle (voice 1, POKEY volume 6) is fixed at full;
  `vol6(v) = min(15, (v*15 + 3)/6)` for voices 2/3/4 (4→10, 7→15, 6→15, 5→13,
  4→10, 3→8, 2→5, 1→3, 0→0). This is a documented mixer-balance conversion,
  not a claim that the NES mixer equals POKEY's linear summing.

Noise-index selection is by **nearest frequency in log space** against the
captured AUDF values: shot/boom by bit rate (long LFSR), ch3 by bit rate
(short LFSR), voice 4 by 93-step pitch (short LFSR). The selected indices are
in §2 and are recomputed/checked by the test from the captures.

## 4. Driver implementation (`src/nes/nes_sound.c`)

- `nes_sound_step()` runs after `game_frame()`; **it returns immediately when
  `game_frames` did not advance**, so the schedule is one step per simulation
  frame regardless of display/main-loop rate (no compensation for the old
  30 Hz loop; the loop fix is in the display/gameplay files).
- SFX: on odd-`$14` frames the driver mirrors the Atari block: if the
  pre-decrement shot/boom counter is nonzero (previous frame counter or the
  current counter), it latches the envelope table at the pre-decrement index
  (`current + 1`, boom index 32 → the contiguous-table edge `$22/$40`). The
  audible noise voice is chosen from the latched volumes each frame.
- ch3/ch4: the driver evaluates the captured patterns every play frame from
  `game_frames & 0x0F` / `(game_frames >> 2) & 0x0F` and the port's presence
  flags (`gs_sound_ch3/gs_sound_ch4`, read from the mirrored target types).
- Attract: writes on a `$30B2` change; triangle sustain writes every frame.
- INIT/attract-timeout/mode transitions as in §2.
- Boot: DMC off, frame-counter IRQ inhibit, pulses+noise enabled at volume 0,
  triangle off, sweep units off, 50% duty/constant volume/halt control bytes.

### Residual approximations and hardware limits (documented, not hidden)

1. **Title voice 4 (bass) is not a pure tone on the NES.** It is a pitched
   short-mode noise at the nearest 93-step pitch: the five captured bass
   pitches (146.6, 220.4, 124.8, 183.7, 164.7 Hz) collapse to **3** NES pitches
   (150.4, 200.5, 120.3 Hz; AUDF `$AD` and `$C1` map to 200.5/150.4). The
   volume cycle 7→0 (scaled) and the timing are exact; the timbre is a buzz,
   not the POKEY square. **[H] audible result.**
2. **Voice 1 uses the triangle** (hollow timbre vs POKEY square, no volume
   control); the other title voices are scaled 15/6 rather than 1:1.
3. **Play noise voices are multiplexed**: at most one of boom/shot/ch3 is
   audible (priority boom > shot > ch3). The original has three simultaneous
   noise channels; overlapping lower-priority voices are dropped. **[H]**
4. **Noise rate/timbre is quantised**: the 2A03 noise LFSR (15-bit long /
   93-step short) is not POKEY's poly-5+17 / poly-5; boom 880 Hz vs 666-983 Hz,
   ch3 1762 Hz vs 1420 Hz, shot maps to 7 index steps. 2A03 noise is not
   band-limited the same way. **[H]**
5. **Console-hold mute is not portable** (the port has no `$02FC` hold state;
   SELECT/OPTION are immediate edges). The mute capability exists via INIT; the
   hold trigger does not. **Verified** non-portability from the port source;
   the Atari behavior is captured.
6. **Held-START repeated INIT** (the Atari re-runs INIT while START is held) is
   not reproduced because the port game logic consumes only the START edge
   (unchanged game file). The sound driver mutes on the edge it sees.
7. **The title's first note** starts from the port's boot phase (`$30B2` step
   increments every 3 game frames); absolute phase is boot-dependent on the
   Atari too. The driver does not write the tune until the first step change
   after boot/mute (matching the Atari's first music-player step), which the
   test treats as the initial step change skip.
8. **`ch4` volume fade is exact** now (pulse 1); its pitch is 329.0 Hz vs
   329.5 Hz (period rounding).
9. **Attract SFX counters** are cleared by the port's game logic in attract
   (unchanged); the driver's play latches are reset on the mode change.
10. **DMC unused**; no sample-based 4th tone was attempted (a DMC square-tone
    generator was evaluated and rejected as a large, risky change; the noise
    bass is the documented compromise).

## 5. Verification (real Mesen run, own server on :9403)

Test: `tests/nes_sound.mjs` — **now uses the real POKEY captures as the
reference** (not C tables). It loads the ROM, arms a Lua inputPolled timeline
with the same real inputs as the Atari capture (`emu.setInput`; port 1 set
before port 0), samples the real APU state per PPU frame into a NES-RAM ring,
dedupes by `game_frames`, and compares:

- **title_attract** (no input): every captured game frame vs the real POKEY
  snapshot at the same music step `$30B2`; checks all four voices, the exact
  periods from the captured AUDF, the scaled volumes, short-noise voice 4, the
  128-active/128-silent blocks and the triangle sustain. The capture's active
  property `AUDC1=$A6, AUDC2/3=$A4, AUDC4=$A0|vol` is asserted first.
- **play_fire** (same real input timeline: START 4, release 4, hold 5, fire
  held 900): for every play frame the expected POKEY registers are taken from
  the real captures by matching the frame's sound state: shot counter
  `$3084`/boom `$3085` → the set of captured `(AUDF,AUDC)` variants for that
  counter (pre-decrement values, including the re-arm-hold variants), and the
  captured ch3/ch4 pattern sequences. The expected NES state is the conversion
  of those captured values; noise source priority, periods, volumes and the
  ch4 pulse are compared. Because the ch3/ch4 pattern phase is boot-dependent,
  a single even frame offset δ (mod 64, same `$14` for both patterns) is fitted;
  it is reported in the evidence. After the real-input timeline the fire is
  released and a type-5 + type-7 target are planted to exercise ch3/ch4
  (supplement, clearly separated; the reference values are still the captured
  patterns).
- **Negative control:** the same test on the old ROM
  (`lead_probe_out/sound_work/before_sound.nes`, SHA-256 `3311D041…83BD`,
  the currently accepted pre-rewrite build): **FAIL**.

### Results (2026-12-16, final 60 Hz build, SHA-256 `54D77887…65E86`)

```
PASS  title reference: real capture active steps are AUDC $A6/$A4/$A4/$A0|vol (4 pure-tone voices)  333 step edges, 0 snapshot conflicts
PASS  title tune vs real POKEY capture: all 4 voices/periods/volumes/mute blocks match  851 frames compared, 0 mismatches, steps seen active=128 silent=128 (want 128/128)
PASS  play reference: real capture $14 phase/patterns for ch3/ch4 derived (all 16 entries filled)  phase mod 64=2; ...
PASS  START -> INIT mute: first play frame all volumes 0, triangle off  gf 32: p1=0 p2=0 nz=0 tri.lc=0
PASS  play SFX/tone vs real POKEY capture: shot, boom, ch3/ch4 patterns, priority, periods, volumes  1114 play frames compared vs captured register variants, 0 mismatches, 0 uncovered states, 87 distinct (sfx84,sfx85) states, 0 history-hold re-arm frames; phase delta=8 (mod 64); first shot gf=44, first boom gf=95
PASS  ch3/ch4 supplement: planted type-5/type-7 presence observed (real-capture patterns checked)  ch3 flag frames=78 (vol>0=78), ch4 flag frames=24 (vol>0=24), plant at n=1004
PASS  pulse control encoding (50% duty, constant volume) on real APU state  duty1=2 const1=true duty2=2 const2=true
SOUND PASS
```

Old ROM (same test): **FAIL** — title 849 frames compared, **1808 mismatches**
(pulse1 467, pulse2 467, noise 407, triangle 467); play 568 frames compared,
**478 mismatches** (noise/ch4 channel), 0 uncovered; the old ROM ran at ~30 Hz
so only 569 game frames were captured in the same input-timeline window.
The final build's main loop was measured at **60.5 game frames/s** on both the
title and in play (2 s wall-clock samples of `game_frames`), so the final gate
is on a 60 Hz ROM.

Evidence (per-run, tag `after`/`before`):
`shots/gates/sound_finish/nes_apu_title_attract_<tag>.json`,
`nes_apu_play_fire_<tag>.json`, `mismatch_title_attract_<tag>.json`,
`mismatch_play_fire_<tag>.json`, `sound_gate_summary_<tag>.json`, and the
POKEY references `pokey_ref_title_attract.json`, `pokey_ref_play_fire.json`,
`pokey_ref_type7_window.json`, `pokey_ref_p2_fire.json` (copies of the real
captures used, side by side with the NES traces). The mismatch rows carry
`gf`, `n`, `atari_state_key`, `channel`, `expected_pokey`, `actual_apu`,
`conversion`.

Model validation (Task A, host only):

```
python tools/sound_validate.py --captures
...
TOTAL corrected-model mismatches: pre-dec SFX 0 / 1710 writes; title 0 / 335 steps; ch3+ch4 0; order 0; parity 0; init 0; hold 0
OLD-MODEL wrong rules on the same captures: post-decrement SFX index would match only 628 / 1710 writes; $14=frame-index would mismatch ch3/ch4 on 1555 frames (captures pin $14 = frame+58 mod 64)
verdict: PASS
python tools/sound_validate.py      # RAM-state validation (11 traces)
...
exit 0 (unchanged: 88,284 sound-state bytes, 0 mismatches)
```

Build: `./build.ps1` **BUILD OK**; ROM 65,552 B; the sound code stays in the
fixed bank. The exact build output and test logs are in `lead_probe_out/sound_work/`.

## 6. Listening checklist (user)


1. **Boot → title**: four voices now — a clean triangle melody (voice 1), two
   square harmony voices (pulse 1/2) and a **buzzy pitched bass** (noise short
   mode) whose volume pulses 7→0 every 8 steps. Steps every 3 frames; ~6.4 s
   active, ~6.4 s silent, repeat. *Expected compromise: bass timbre is a buzz,
   not a square; triangle melody is hollow; voice 3 is not a separate pulse.*
2. **Press START**: silence immediately (INIT mute); title stops.
3. **Fire (A)**: a **noise zip** rising in pitch (NOT a square chirp), fading
   out — the original's shot is distortion-000 noise. It is quiet-ish by
   design; the tail goes ultrasonic on the POKEY (and the 2A03 pulse of the
   old wrong mapping is gone).
4. **Hit a target**: an explosion **noise** burst with a clear volume pulse
   (0→15→0) and a falling noise rate; ~1 s. (No longer a square "boom".)
5. **While a type-5/6 target is alive**: a low periodic buzz at ~1.8 kHz
   noise-clock (2A03 approximation of the 1.4 kHz 5-bit-poly buzz), pulsing
   volume 2..5 in a 16-frame pattern. It is masked while a shot/boom is
   sounding (one noise channel) and returns when they finish.
6. **While the type-7 special target is alive**: a steady ~329 Hz pulse tone
   with the original's slow 6→1 volume fade every 4 frames.
7. **Let the round end / timer expire**: attract returns; the title tune
   resumes from the next step change.
8. Optional: OPTION/SELECT etc. still work; sound must not affect gameplay.

The **final listen is the user's**; all audible claims above are **[H]** until
then.

## 7. Files (2026-12-16 rewrite)

- Rewritten: `src/nes/nes_sound.c`, `src/nes/nes_sound.h`, `tools/sound_model.py`
  (SFX pre-decrement index fix), `tools/sound_validate.py` (`--captures`
  live-capture mode; model fixes), `tests/nes_sound.mjs` (real POKEY captures
  as reference; real-input + APU trace; negative-control-friendly),
  `docs/STAGE6_SOUND.md`, `docs/atari_sound_inventory.md` (§0/§5 corrections +
  validation section).
- Unchanged: shared game logic, `src/nes/nes_boot.c` (sound hook signature
  unchanged), build script, all display/gameplay files, `HANDOFF.md`,
  `PROGRESS.md`, `AGENTS.md`, `PORTING_PLAN.md`, `NEXT_SESSION.md`.
- `tests/data/nes_sound.json` is the old test's output and is now **stale**
  (the new test writes evidence under `shots/gates/sound_finish/`).
