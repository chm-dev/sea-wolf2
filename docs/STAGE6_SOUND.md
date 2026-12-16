# Stage 6 — Sound: POKEY → 2A03 (PORTING_PLAN §4 Stage 6, D11)

Status: **implemented 2026-12-16, build + tests pass, NOT yet listened to by the
user.** Sources: `docs/atari_sound_inventory.md` (SND — the live POKEY goldens),
`docs/atari_models.md` §"Sound state" (4e), `docs/ATARI_RE_SPEC.md` §7,
`tools/sound_model.py` (tables, image-verified), `info/LESSONS.md` §Sound,
River Raid's shipped `src/sound.c` + `tests/nes_sound.mjs` (Mesen APU-state
method). Implementation: `src/nes/nes_sound.c/.h`, hooked in
`src/nes/nes_boot.c` (`platform_boot` → `nes_sound_boot`, `platform_frame` →
`nes_sound_step` before `game_render`). Test: `tests/nes_sound.mjs`.

No shared game-logic file was touched; host parity is unchanged
(340 frames, 0 mismatches).

## 1. Channel allocation and priorities (the G4 design)

The 2A03 has two pulses, one triangle, one noise channel; the game uses four
POKEY channels in play and four tonal voices in attract. Channel ownership is
exclusive per mode in the original (*verified*, SND §2 — no two writers target
one channel in the same mode), and attract/play never overlap, so the port
maps each mode independently onto the same four NES channels:

| NES channel | attract (title tune) | play | why |
|---|---|---|---|
| pulse 1 | title voice 1, AUDC `$A6` | **ch1 shot SFX** (`$3084` envelope) | primary voice / primary SFX |
| pulse 2 | title voice 2, AUDC `$A4` | **ch2 boom SFX** (`$3085` envelope) | the boom's 15→0 volume fade needs a pulse channel (the triangle has no volume) |
| triangle | title voice 3, AUDC `$A4` | **ch4 type-7 presence tone** | the only third tonal voice; ch4 is a steady tone, a good triangle fit, pitch exact |
| noise | *silent* — title voice 4 **dropped** (G4) | **ch3 type-5/6 periodic noise** | poly `001` → noise channel |

Priorities / overrides (all from SND):

- **No channel contention by design** — the modes are exclusive and each mode's
  writers are disjoint (shot/boom/ch3/ch4 vs. the music player). The port
  reproduces this with one state machine per mode; no prioritisation logic is
  needed.
- **INIT mute** (SND E6: AUDCTL + AUDC1-4 ← 0): reproduced as volume-0 on all
  channels + triangle/noise disabled. NES-side detection: the START frame
  (`game_start_edge`, same frame `gs_init_game` ran) and the attract-timeout
  re-init frame (countdown wrapped so `sw_os` tout hi byte = `$7F`, lo = `$FF`
  — the one frame `gs_init_attract` runs on). Boot starts silent anyway.
- **Console-hold mute** (SND E6, `$09E8-$09FD`): **not portable** — the port has
  no console-key state (the `$02FC` latch has no NES equivalent; gate G2 is
  still open, `docs/STAGE4_GAMEPLAY.md` deviation 1). The mute *capability*
  exists (`sound_init_mute`); the trigger does not. Documented, not faked.
- **Attract SFX clears** (`$079F/$07A2`): already in the ported `game.c`
  (foreground clears `$3084/$3085` every attract frame); the sound driver
  re-syncs its diff trackers from those bytes, so no stale envelope survives a
  mode change.

### G4 compromises (4 POKEY voices vs 2A03)

1. **Title voice 4 dropped.** The four title voices are all tonal (AUDC
   `$A6/$A4/$A4` + the `$A7..$A0`-cycling v4); three tonal channels exist
   (2 pulses + triangle). Options considered: (a) drop v4 — kept; (b) re-voice
   v4 on the noise channel — rejected: v4 is a 3.5-6 kHz tonal line with a
   7→0 volume swell, broadband hiss is a worse lie than silence; (c) arpeggiate
   v4 against v1 on one pulse — rejected: muddies the melody the other three
   voices carry cleanly. Consequence: the tune plays as a 3-voice arrangement;
   pitch tables of v1-v3 are exact.
2. **Triangle timbre for two "pure tone" roles.** POKEY AUDC poly `101`
   (`$A0..$A7` family) is treated as pure-tone per SND §0; on the 2A03 title v3
   and the ch4 tone go to the triangle (hollower than a pulse). No alternative
   exists without a 4th tonal channel.
3. **ch4 volume descent approximated.** The original cycles AUDC4
   `$A6,$A6,$A5,$A5,$A4,$A4,$A3,$A3,$A2,$A2,$A2,$A2,$A1,$A1,$A1,$A1`
   (a slow 6→1 fade over 64 frames, `$1F32[($14>>2)&15]`). The triangle has no
   volume control, so the port plays the tone at fixed amplitude. The pitch
   (`$60` divider) is exact.
4. **ch3 noise rate approximated.** POKEY ch3 is poly `001` (a periodic
   distortion burr, divider `$2C` ≈ 710 Hz base) with the `$1F22[$14&15]`
   volume pattern `2,2,3,4,5,4,3,2`×2. The NES noise channel is an LFSR with
   no sub-9 kHz rate; the port uses the **darkest** period index (2 of the
   16-entry table) and carries the volume pattern faithfully. Texture is
   "noise-ish buzz with the right pulsing", not the original burr. *[H]*
5. **Shot SFX is near-inaudible on both machines — kept faithful.** The
   `$1EA2` divider sweep runs `$06→$00`: on POKEY that is ≈4.5 kHz rising to
   ≈32 kHz (ultrasonic) while the volume falls 8→0; on the 2A03 the same table
   gives periods 24→3, and the 2A03 mutes pulse outputs with period < 8, so the
   tail is silent exactly where POKEY goes ultrasonic. The audible part is a
   short rising zip that dies out — that is what the original sounds like too.

## 2. Conversion (POKEY → 2A03)

### Clock choice — why 63920

The game writes AUDCTL = `$00` once at INIT and never again (*verified*, SND
§0 / RE §7). The documented conversion for this workspace (SND §5, from
`info/LESSONS.md` / River Raid, re-stated in RE §7) is

```
f_pokey = 63920 / (2 * (AUDF + 1))          [Hz]   ("64 kHz" clock)
pulse period  P = 111861/f - 1  = 7*(A+1)/2 - 1      (rounded, 11-bit)
triangle T   = 1789773/(32*f) - 1 = 7*(A+1)/4 - 1    (rounded, 11-bit)
```

The task brief's alternative reading (1.7897725 MHz fast clock) would put
every tone of this game above ~8 kHz (title 8-19 kHz, boom 9-14 kHz, shot
mostly >100 kHz) — an incoherent sound design — while 63920 yields the
musical ranges below and is the conversion the sibling port shipped and this
workspace's own docs standardise on. Both readings agree on all *relative*
pitches; the choice is marked here as a documented-convention decision, and
the audible result stays *[H]* until the user's listen (checklist §6).

### Resulting ranges (all values from the goldens' tables)

| source | AUDF range | f_pokey | NES | period |
|---|---|---|---|---|
| title v1 (`$08C1`) | `$2F..$6C` | 666..293 Hz | pulse 1 | 167..381 |
| title v2 (`$08E1`) | `$39..$90` | 551..220 Hz | pulse 2 | 202..507 |
| title v3 (`$0901`) | `$48..$AD` | 438..184 Hz | triangle | 127..304 |
| shot (`$1EA2`) | `$06→$00` | 4474→31960 Hz | pulse 1 | 24→3 (<8 = muted) |
| boom (`$1F02`) | `$40→$5F` | 492..333 Hz | pulse 2 | 227..335 |
| boom edge (`$1F22[0]`) | `$22` | 913 Hz | pulse 2 | 122 (vol 0) |
| ch3 (`$2C` fixed) | — | 710 Hz base | noise idx 2 | volume pattern only |
| ch4 (`$60` fixed) | — | 329.5 Hz | triangle T=169 | → 328.9 Hz |

Volume: POKEY AUDC bits 3-0 and the NES constant-volume fields are both 4-bit
amplitudes → mapped 1:1 (no scaling).

### AUDC decode → channel kind (SND §0)

- `$00..$0F` (ch1/ch2 SFX): undistorted divider = square → **pulse, 50% duty**.
- `$22..$25` (ch3): poly `001` → **noise**.
- `$A0..$A7` (title, ch4): pure-tone family → **pulse** (title v1/v2) or
  **triangle** (title v3, ch4 — see compromise 2).

## 3. APU programming (`src/nes/nes_sound.c`)

Register layout used (nesdev APU page, cross-checked against Mesen state
readbacks — see §5 bugs): `$4000/$4004 = DDLC VVVV` (bits 7-6 duty, bit 5
length-halt, bit 4 constant volume, bits 3-0 volume); `$400C = --LC VVVV`;
`$400E = M--- PPPP` (period index); triangle `$4008 = C RRRRRRR` + `$400A/$400B`
period; `$4015` channel enables; `$4017 = $40` (frame-counter IRQ inhibit).

Design choices:

- **Constant volume + length-halt everywhere** (`0xB0` pulses, `0x30` noise):
  the envelope generator is bypassed, lengths are frozen, so a channel sounds
  exactly what was last written until changed — one write per event, no
  envelope-timing coupling to the frame counter.
- **Triangle sustain**: `$4008 = $FF` (LC control + max load) rewritten every
  frame the tone is present; `$4015` bit 2 gates it on/off (nesdev: silencing
  stops the channel holding its last value — noted, inaudible in practice).
- **Pulse period writes** go to `$4002/$4003` (and `$4006/$4007`); a `$4003`
  write resets pulse phase — the POKEY channels retriggered per write too, so
  this matches the original's behaviour.
- **Period < 8 mutes the pulse** (2A03 fact) — used as-is for the shot tail.

### Frame timing / per-frame schedule

`nes_sound_step()` runs once per frame from `platform_frame()` **after**
`game_frame()` — the same frame that updated `$3084/$3085/$30B2` and ran
`ob_sound_presence()`. Per frame it does:

1. **INIT-mute detection** (START edge / tout re-init signature, §1).
2. **Attract**: on a `$30B2` change — active step (`< $80`): write v1/v2
   pulse period+volume and v3 triangle period (tables indexed
   `($30B2>>2)&31`), enable triangle; silent step (`>= $80`): mute pulses +
   triangle. Noise stays off.
3. **Play**:
   - **SFX envelopes** on odd `game_frames` (the port's `$14` parity — the
     same parity `ob_sfx_tick` decrements on): if `$3084` changed since the
     previous frame, write pulse 1 from `table[$3084+1]` — the **pre-decrement
     index** (SND §3 correction); same for `$3085` → pulse 2, with the
     **index-32 edge** (`pre == 32` → freq `$22`, ctrl `$40` → volume 0, the
     contiguous-table quirk of the original, reproduced not corrected).
   - **ch3**: every frame, noise volume ← `$1F22[$14 & $0F]` when
     `gs_sound_ch3`, else 0; `$4015` bit 3 follows.
   - **ch4**: every frame, triangle period ← `tri($60)` + `$4015` bit 2 when
     `gs_sound_ch4`, else disabled.

Boot sequence (`nes_sound_boot`, called from `platform_boot`):
`$4010=$80` (DMC off), `$4015=$00`, `$4017=$40` (frame counter, IRQ inhibit —
the Stage 6 brief's init), both pulse ctrls `$B0` + periods, `$4008/$400A/$400B`
cleared, `$400C=$30`, `$400E=$02`, `$400F=$F8`, then `$4015=$03` (pulses
enabled, silent at volume 0).

### Per-effect register schedules (what actually gets written)

**Title step s (active)** — e.g. s=1 (idx 0): `$4000=$B6, $4002=$7D,
$4003=$01` (v1: P1[0]=$6C → 381); `$4004=$B4, $4006=$FB, $4007=$01` (v2:
P2[0]=$90 → 507); `$400A=$00, $400B=$26, $4008=$FF` (v3: P3[0]=$AD → 304);
`$4015=$07`. Silent step: `$4000=$B0, $4004=$B0, $4015=$03`.

**Shot** (fire sets `$3084=$1F`; first odd frame writes pre=`$1F`):
`$4000 = $B0|SHOT_CTRL[pre]`, `$4002/$4003 = period(SHOT_FREQ[pre])` —
31 writes over ~62 frames: `$B8`/24, `$B8`/24, `$B8`/20, … down to
`$B0`/3 (volume 0, then silent). Verified frame-exact by the test (§5).

**Boom** (hit sets `$3085=$20`; first write pre=`$20` = the edge):
`$4004=$B0` (vol 0), `$4006=$7A, $4007=$00` (period(0x22)=122) — silent
first frame exactly like the original — then `$4004=$BF`/335 (pre=`$1F`,
period(0x5F)=335), …, `$B8`/…, `$B0`/230 (vol 0) — 32 writes/~64 frames.

**ch3**: `$400C = $30 | ($1F22[$14&15] & $0F)` each play frame (values
`$32..$35`), `$4015` bit 3 on/off with presence.

**ch4**: `$4008=$FF, $400A=$01, $400B=$16` (T=169), `$4015` bit 2 on/off
with slot-1 type-7 presence.

**INIT mute**: `$4000=$B0, $4004=$B0, $400C=$30, $4015=$03`.

## 4. Test method

`tests/nes_sound.mjs` arms a persistent Lua `endFrame` sampler that logs, per
frame, the APU state (`apu.square1/2.realPeriod`, envelope volumes, duty/const,
`apu.noise.envelope.volume`, `apu.triangle.sequencePosition/linearCounter`)
plus the mirrored state bytes (`$3084/$3085/$30B2`, mode, `gs_sound_ch3/ch4`)
into a NES-RAM ring at `$0600` (14×18 B, double-read torn-write protection,
dedup by `game_frames`). The test polls the ring while the ROM runs free and
replays the port's write rule (pre-decrement index, odd-`$14` parity, edge-32)
over the observed counters, comparing every logged frame. This checks the
APU against the *same state bytes the game logic produced*, not against the
driver's intent. Real output: §5.

Known method limits: Mesen's `triangle.timer.period` proved phase-dependent
(not a function of the period register) so the triangle pitch is verified via
the sequencer running + the linear-counter sustain write, not via a period
readback; the noise period index is write-only in practice (Mesen's
`noise.timer.period` readback stayed constant) so ch3 is verified by volume
pattern + enable state.

## 5. Test results (real output, 2026-12-16)

Build: `BUILD OK`, ROM 65,552 B (PRG 65,536 — unchanged size, sound code fits
the fixed bank), free internal RAM 736 B (was 755; the driver adds 19 B of
state). `_CODE C000-EC47`.

`node tests/nes_sound.mjs` (fresh Mesen, NTSC, :9100) — **12/12 PASS**:

```
PASS  frame loop running  game_frames=1
PASS  pulse control encoding (50% duty + constant volume on both pulses)  duty1=2 const1=true duty2=2 const2=true
PASS  title active block: pulse1/2 = $08C1/$08E1 table periods, volumes 6/4, noise silent  532 frames sampled, 0 bad
PASS  title silent block (steps $80+): pulses + noise muted  382 frames sampled, 0 bad
PASS  title triangle: linear counter held at 127, sequencer advancing  tlc==127 on all 532 active frames: true; distinct sequencer positions: 7
PASS  START -> INIT mute: pulse1/2 + noise volume 0 from the mode-change frame  23 play-mode frames from gf 1062; first: v1=0 v2=0 nz=0
PASS  shot SFX: pulse1 follows $1EC2/$1EA2 at the pre-decrement index on odd frames  31 envelope writes, 0 bad, first pre=31
PASS  shot SFX: ends silent (volume-0 tail)  95 tail frames, all v1=0: true
PASS  boom SFX: pulse2 follows $1EE2/$1F02 incl. the index-32 edge write  48 writes, 0 bad, first pre=31 (edge32 observed: true; firstBoom gf=1611 p2=122 v2=0)
PASS  boom SFX: ends silent (volume-0 tail)  24 tail frames, all v2=0: true
PASS  ch3 noise: volume follows $1F22[$14 & $0F] while type 5/6 present  24 ch3 frames, 0 bad
PASS  ch3 noise: silent again once no type 5/6 target is present  nz=0 ch3=0 nz=0 ch3=0 nz=0 ch3=0
PASS  ch4: triangle sequencer running + linear counter held while slot-1 type 7 present  29 frames, 13 distinct sequencer positions, tlc127=true
PASS  ch4: presence flag clears when the target goes  23 post-clear frames
SOUND PASS
```

Regressions on the same ROM (fresh Mesen): `nes_smoke` **5/5 SMOKE PASS**,
`nes_display` **13/13 DISPLAY PASS**, `nes_gameplay` **21/21 GAMEPLAY PASS**,
`nes_flow` **18/18 FLOW PASS**; host parity **340 frames, 0 mismatches**
(`HOST GAMEPLAY OK`). Data: `tests/data/nes_sound.json`.

Notes on the run: the ch3 check exercised the natural path (a type-5/6 target
spawned during held fire; the deterministic plant-fallback exists but was not
needed). The ch4 check plants slot-1 type 7 directly (type-7 spawns are
RNG-gated and rare in a short window — same practice as the timer poke in
`nes_gameplay.mjs`). The boom check moves to the left clamp first (hits from
the centre spawn miss; `nes_gameplay.mjs` lands hits from the clamp too).

### Bugs found and fixed during development (kept here so they aren't repeated)

1. **Pulse-2 control register mix-up**: mute paths wrote `$4001` (pulse 1's
   *sweep* register) instead of `$4004` — pulse 2 never muted (caught by the
   ring sampler: 382/382 silent-block frames wrong, pulse 1 fine).
2. **Control-byte layout**: first attempt used `$E0` (assumed bit6=constant,
   bits5-4=duty). The real `$4000` layout is `DDLC VVVV` (nesdev; Mesen
   confirmed): bits7-6 duty, bit5 halt, bit4 constant. Correct bytes: pulses
   `$B0|vol`, noise `$30|vol`. Verified live: Mesen reports duty index 2
   (50%) + constantVolume on both pulses.
3. **Torn ring reads**: a poller that read ring slots one at a time caught
   half-written entries; fixed with whole-ring double reads + per-slot
   stability check.

## 6. Listening checklist (user playtest)

ROM `roms/seawolf2.nes` (built, **not** play-tested/listened).

1. **Boot → title**: three-voice tune, steps every 3 frames; every 128 steps
   (~6.4 s) a ~6.4 s silent block, then it resumes. Voices: two chip-square +
   one hollow (triangle). *Expected compromise: a fourth melodic voice from
   the original is absent (G4-1); timbre is chip anyway.*
2. **Press START**: audio cuts to silence immediately (INIT mute), title stops.
3. **Fire (A)**: short rising zip, fading out — quiet by design (both machines
   push most of it ultrasonic; G4-5). If it is *completely* inaudible on your
   setup, that matches the original's character, not a bug.
4. **Hit a target**: descending boom with a clear loud→soft fade (~1 s).
5. **During play, watch for a buzzing layer** when certain targets (types
   5/6) are alive; it pulses in a 16-frame pattern and stops when they die.
6. **When the special slot-1 target (type 7) is alive**: a steady mid tone
   (~330 Hz) while it lives, gone when it dies. *Expected compromise: the
   original's slow volume fade on this tone is absent (G4-3).*
7. **Let the round end / timer expire**: attract returns, title tune resumes.
8. Optional: OPTION/SELECT etc. still work — sound must not affect gameplay.

## 7. Known limits

- G4-1..G4-5 above (dropped title voice 4; triangle timbre ×2; ch4 fade
  dropped; ch3 noise rate approximated; shot near-inaudible by faithfulness).
- Console-hold mute not portable (no NES input equivalent; G2 open).
- `$14`/music-step absolute phase is boot-dependent on the Atari too; the port
  reproduces structure/tables, not any specific capture's phase.
- Captures are register values, not audio: pitch/volume fidelity is by
  conversion; final confirmation is the §6 listen. All audible-result claims
  here are *[H]* until then.
- Mesen-verified state ≠ hardware-verified output (triangle-stop DC hold etc.
  are documented hardware behaviour, not measured here).
- The DMC channel is unused/off (`$4010=$80`), as in the original's use of
  POKEY-only sound.

## 8. Files

- New: `src/nes/nes_sound.c`, `src/nes/nes_sound.h`, `tests/nes_sound.mjs`,
  `tests/data/nes_sound.json`, this doc.
- Changed: `src/nes/nes_boot.c` (sound boot + per-frame step hooks).
- Unchanged: all shared game logic, `PORTING_PLAN.md`, `AGENTS.md`, build
  script (sound code links into the existing fixed bank; ROM size unchanged).
---

Lead verification (2026-12-16): rebuilt from the working tree (`build.ps1`: BUILD OK, ROM
65,552 B, free RAM 736 B) and re-ran `node tests/nes_sound.mjs` on a fresh Mesen: 14/14
checks PASS, SOUND PASS (pulse control encoding, title active/silent blocks 532/382
frames 0 bad, triangle sequencer, START mute same frame, shot envelope 31 writes 0 bad
pre-decrement index, shot silent tail, boom envelope 48 writes 0 bad incl. the index-32
edge write, ch3 noise `$1F22[$14&$0F]` 45 frames 0 bad, ch4 triangle while type-7
present). Accepted with the G4 compromises listed (title voice 4 dropped; triangle timbre
for v3/ch4; ch4 fade lost; ch3 noise rate approximated; shot near-inaudible by
faithfulness). All audible-result claims remain the user's listening checklist (§6).
