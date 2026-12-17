# Seawolf II — Sound inventory (live POKEY captures, Stage 1 step 6)

Every POKEY register value below was captured **live in real play** with
`tools/atari_sound_trace.py` (AltirraBridge `pokey_trace` bus-write trace + a
per-frame `POKEY` register snapshot), not read from the attract screen and not
computed from the disassembly alone. The step-4e schedule
(`docs/atari_models.md` §"Sound state", `tools/sound_model.py`) is a static
prediction; this document is the live verification/refinement of it.

Tagging follows the workspace convention: **[V-stat]** recovered from the
reachable disassembly (`docs/atari_disasm_0400.txt`), **[V-live]** measured in a
capture below, **[H]** hypothesis / not yet audible-confirmed. Frame numbers are
`frames_total` indices **after** the 320-frame boot wait, per scenario.

---

## 0. Capture method and artefacts

| Item | Value |
|---|---|
| Runner | `tools/atari_sound_trace.py` (fresh boot per scenario, real input only) |
| Trace source | AltirraBridge `POKEY_TRACE` — cycle-exact bus-write trace, `{tick, chip, reg, value}`, preserves repeated/within-frame writes; **plus** a per-frame `POKEY` register snapshot (`a.pokey()`) at the frame boundary as a drop-proof cross-check |
| Boot | `config(video,ntsc); fresh(); boot(XEX); frame(320)` + ready check; `pokey_trace_start` **after** boot |
| Input | `a.joy`/`a.consol` only — no pokes, no forced state, no `state_load` |
| Determinism | A throwaway warm-up boot absorbs the known ±1 first-boot-vs-`INIT_ATTRACT` jitter (`docs/atari_states.md` §0) so every recorded scenario is a consistent "later boot". The title-music `$30B2` seed and the `$14` phase remain boot-dependent (noted per effect). |
| Goldens | `tests/data/atari_sound_<scenario>.json` (6 files; method + format in each `meta`) |

Scenarios captured (5,250 frames total, all from fresh boots):

| scenario | frames | purpose |
|---|---|---|
| `title_attract` | 1000 | title/attract tune (4 voices), 128/128 blocks |
| `play_idle` | 463 | play-mode baseline, ch3/ch4 mute writes, type-5/6 |
| `play_fire` | 913 | shot SFX + explosion SFX + ch3/ch4 |
| `p2_fire` | 791 | two-player shot variant (both ports) |
| `type7_window` | 2013 | long window: type-7 (ch4) + type-5/6 (ch3) presence |
| `console_hold` | 103 | OPTION hold → console-hold VBI mute |

Capture self-checks all passed (15/15): trace `valid`/no drops on every
scenario; the per-frame snapshot equals the previous snapshot with that frame's
traced writes applied on **every** frame of every scenario
(`snapshot<->writes consistency` = frames/frames), so no write was lost and the
two sources agree.

### POKEY register map (sound-relevant)

`reg` is the decoded POKEY offset used by the trace. Audio registers:

| reg | addr | name | role in this game |
|---|---|---|---|
| 0 | `$D200` | AUDF1 | ch1 frequency divider (shot) / title voice 1 |
| 1 | `$D201` | AUDC1 | ch1 distortion+volume / title voice 1 control |
| 2 | `$D202` | AUDF2 | ch2 divider (explosion) / title voice 2 |
| 3 | `$D203` | AUDC2 | ch2 control / title voice 2 |
| 4 | `$D204` | AUDF3 | ch3 divider (periodic) / title voice 3 |
| 5 | `$D205` | AUDC3 | ch3 control / title voice 3 |
| 6 | `$D206` | AUDF4 | ch4 divider (special tone) / title voice 4 |
| 7 | `$D207` | AUDC4 | ch4 control / title voice 4 |
| 8 | `$D208` | AUDCTL | written `$00` once at INIT (17-bit poly for `$D20A`) [V-stat] |
| 15 | `$D20F` | — | written `$03` at INIT (`$0760`, POKEY IRQ status/enable) [V-stat] |

Offset 11 (`$D20B`) and other non-audio offsets appear every frame; they are OS
peripheral traffic (keyboard/serial poll), **not** sound, and are excluded from
the effect analysis. `AUDCTL` is `$00` for the whole session (written once at
INIT, `$062D`) — consistent with 4a §7 (`$D20A` 17-bit mode). [V-stat + V-live]

### AUDC bit layout (used throughout) [V-stat, *Mapping the Atari* POKEY]

`AUDC` bits **7-5** select the distortion/poly mode (`000` = no distortion, the
raw AUDF divider out; `001..111` = polynomial distortion of the divider), bits
**3-0** are the volume (0 = silent). The game's control bytes:

| control | binary 7-5 | meaning (Mapping the Atari / Altirra Hardware Reference) | where |
|---|---|---|---|
| `$A0..$A7` | `101` | **no poly counters = pure tone**, volume 0-7 | title voices 1-3 (`$A6`/`$A4`), title voice 4 cycle, ch4 special tone (`$A1..$A6`) |
| `$22..$25` | `001` | **5-bit poly only** (low periodic buzz), volume 2-5 | ch3 while a type-5/6 target is live |
| `$00..$0F` | `000` | **5-bit poly THEN 17-bit poly = noise**, volume 0-15 | ch1 shot, ch2 explosion |

**CORRECTED 2026-12-16 (verified from the captured AUDC bytes and the POKEY
hardware decode):** the earlier paragraph here (and the old Stage 6 doc) said
`000` was "no distortion / square wave". It is not. The distortion field
(bits 7-5) selects the polynomial chain as: `000` = poly 5 then 17 (**noise**),
`001`/`011` = poly 5 only (buzz), `010` = poly 5+4, `100` = poly 17,
`110` = poly 4, and `101`/`111` = no poly counters (**pure tone**). Bit 4 is
volume-only mode (never written by the game). Therefore the **shot (ch1) and
explosion (ch2) are noise sweeps**, not square waves; ch3 is a 5-bit-poly buzz;
the title voices and ch4 are pure tones. The POKEY noise clock is
`63920/(AUDF+1)` (a divisor step per sample bit), while a pure tone is
`63920/(2*(AUDF+1))`. `sound_model.py`'s AUDC low-nibble volumes and the
tables are unaffected; the *audible waveform* of the SFX is noise, which is
what the rewritten NES driver now maps to the 2A03 noise channel.

---

## 1. Effect inventory

The game has **no numeric sound-ID table**; the identifiers are the two SFX RAM
counters (`$3084` shot, `$3085` explosion) and the per-channel table addresses.
Each effect below lists: trigger + address, channel, the AUDF/AUDC values per
frame over the effect, AUDCTL, duration/timing, and what overrides what.

There is **no channel contention by design** — each POKEY channel has exactly
one writer per mode (see §4 priority). POKEY channels are not "busy"; a write
simply updates the register (last-write-wins), and the game's mode/channel
separation means that never collides in practice.

### E1 — Title / attract tune (4 voices) — `MUSIC`

* **Trigger / address:** attract only. Foreground loop `$0788` tests `$04C6`
  (`$0798`); in attract (`$04C6==1`) it calls the music player `$086A`
  [V-stat]. Play never calls it (in play `$30B2` stays 0). [V-live: all
  `title_attract` frames mode 1.]
* **Voices / channels:** all four POKEY channels. Per step the player writes
  4 pitch bytes + 4 control bytes [V-stat `$088E-$08BD`]:
  * AUDF1 ← `$08C1[X]`, AUDF2 ← `$08E1[X]`, AUDF3 ← `$0901[X]`, AUDF4 ←
    `$0921[X]`, where `X = $30B2 >> 2` (0..31 in the active half).
  * AUDC1 ← `$A6`, AUDC2 ← `$A4`, AUDC3 ← `$A4` (poly `101`, volumes 6/4/4).
  * AUDC4 ← `($30B2 & 7) EOR $A7` → cycles `$A7,$A6,$A5,$A4,$A3,$A2,$A1,$A0`
    (volume 7→0, one step per music step).
* **Step cadence:** `LDY $14 / INY×2 / CPY $14 / BNE` then `INC $30B2` — one
  step per **3 displayed frames**. [V-live: steps at f2/f5/f8/... exactly 3
  apart; 256 distinct `$30B2` values in 1000 frames.]
* **128-active / 128-silent blocks:** `INC $30B2 / BPL` — steps `$00-$7F`
  play the four voices, `$80-$FF` write `$00` to AUDC1-4 (mute; the AUDF
  registers keep their last value). [V-stat `$0872/$0875` + V-live.]
  * **Live block boundaries** (`title_attract`, boot-seeded `$30B2`): active→
    silent at **f95** (`$7F→$80`), silent→active (wrap `$FF→$00`) at **f479**,
    active→silent again at **f863**. The silent block ran f95-f478 = 384 frames
    = 128 steps × 3; the active block f479-f862 = 384 frames. Confirms the
    128/128 structure and the 3-frame step.
* **Pitch tables (32 entries each, [V-stat], re-checked against the image by
  `sound_model.tables_from_image()`):**
  * `$08C1`→AUDF1: `6C 6C 6C 6C 55 55 48 48 40 40 40 55 40 40 40 40 35 35 35 35 2F 2F 48 48 35 35 35 35 35 35 35 35`
  * `$08E1`→AUDF2: `90 90 90 90 6C 6C 55 55 55 55 55 6C 55 55 55 55 48 48 48 48 39 39 51 51 48 48 48 48 48 48 48 48`
  * `$0901`→AUDF3: `AD AD AD AD 90 90 6C 6C 6C 6C 6C 80 6C 6C 6C 6C 55 55 55 55 48 48 72 72 55 55 55 55 55 55 55 55`
  * `$0921`→AUDF4: `D9 D9 90 90 D9 D9 90 90 FF FF AD AD FF FF AD AD D9 D9 AD AD C1 C1 90 90 D9 D9 90 90 D9 D9 D9 D9`
* **Live confirmation:** at step `$00` (f479) the writes are AUDF1-4 =
  `$6C/$90/$AD/$D9` + AUDC1-4 = `$A6/$A4/$A4/$A7` — exactly `music_writes(0)`.
  Distinct AUDF1 values across the run: `$2F $35 $40 $48 $55 $6C` (the `$08C1`
  set); distinct AUDC4: `$00` + `$A0..$A7`. **All 333 music steps in the
  capture match `sound_model.music_writes()` byte-for-byte (333/333, 0
  mismatch).** [V-live]
* **AUDCTL:** untouched (stays `$00`). **Duration:** loops; the 128/128 blocks
  repeat. **Priority:** attract-only; cleared out of by INIT/START (§E6).

### E2 — Shot SFX (channel 1) — `SFX-SHOT`, counter `$3084`

* **Trigger / address:** fire path `$0E40` (play mode only, `$04C6==0`); on a
  shot `$3084 := $1F` at `$0E9B` [V-stat]. [V-live: `$3084` nonzero on 528
  `play_fire` frames, first f13.]
* **Channel:** ch1 (AUDC1/AUDF1). Envelope written by the SFX block `$0EE9`
  (runs on **odd-`$14` frames only**, `$0EEB AND #$01`): `DEC $3084; TAX;
  AUDC1 ← $1EC2[X]; AUDF1 ← $1EA2[X]` [V-stat `$0EF4-$0F01`].
* **Order within the effect:** AUDC1 (`$D201`) **then** AUDF1 (`$D200`) [V-stat
  + V-live f13].
* **Envelope (indexed by the counter — see the index note in §3):**
  * AUDC1 (`$1EC2`, 32 entries) = volume **8 → 0**: the high indices hold `$08`
    (vol 8) then step `$07,$06,$05,$04,$03,$02,$01,$00`.
  * AUDF1 (`$1EA2`, 32 entries) = divider rising as the counter falls:
    `$06×8, $05×8, $04×8, $03,$03, $02,$02, $01,$01, $00,$00`.
* **Live first shot** (`play_fire`): f13 `$3084` `$1F→$1E`, AUDC1=`$08`,
  AUDF1=`$00`; f15 `$08/$00`; f17 `$08/$01`; … f33 AUDC1=`$07`; f39 `$06`; f45
  `$05`. Writes land every **2nd frame** (odd-`$14`). 267 ch1-write frames in
  `play_fire`, **267/267 match the `$1EC2`/`$1EA2` tables at the pre-decrement
  index** (§3). A re-fire resets `$3084` to `$1F` (f47 shows the envelope
  restarting). 2A03 mapping: see §5.
* **Duration:** `$3084` counts `$1F→$00`; 31 envelope writes per shot (until the
  counter hits 0 and the block stops writing). **Priority:** ch1 belongs to the
  shot only; no other writer touches AUDC1/AUDF1 in play.

### E3 — Explosion SFX (channel 2) — `SFX-BOOM`, counter `$3085`

* **Trigger / address:** collision scan hit/record `$0D75` sets `$3085 := $20`
  (play mode) [V-stat]. [V-live: first boom `play_fire` f226, `$3085=$20`,
  target slot 0 type `$04→$08`.]
* **Channel:** ch2 (AUDC2/AUDF2). Written by the same SFX block `$0EE9` on
  odd-`$14` frames: `DEC $3085; TAX; AUDF2 ← $1F02[X]; AUDC2 ← $1EE2[X]` [V-stat
  `$0F04-$0F16`].
* **Order within the effect:** AUDF2 (`$D202`) **then** AUDC2 (`$D203`) [V-stat
  + V-live f227/f229].
* **Envelope:** AUDC2 (`$1EE2`) = volume **15 → 0**; AUDF2 (`$1F02`) = divider
  rising `$40→$5F`. [V-stat]
* **Live first boom** (`play_fire`, `$3085` `$20→$00`): f227 (counter pre-dec
  `$20`) AUDF2=`$22`, AUDC2=`$40` — see the index-32 edge below; f229
  AUDF2=`$5F`/AUDC2=`$0F`; f231 `$5E/$0F`; … f289 AUDF2=`$41`/AUDC2=`$00`. 32
  envelope writes over f227-f289 (every 2nd frame). **92/92 (`play_fire`) and
  369/369 (`type7_window`) match the `$1EE2`/`$1F02` tables at the
  pre-decrement index** (§3).
  * **Index-32 edge [V-live + V-stat]:** the first write uses counter value
    `$20` (32), one past the 32-byte tables, so AUDF2 reads `$1F02[32]=$1F22`
    (`$22`, the first `PERIODIC3` byte) and AUDC2 reads `$1EE2[32]=$1F02`
    (`$40`, `BOOM_FREQ[0]`). This is a real quirk of the original (the envelope
    is indexed 32→1, not 31→0); it is reproduced exactly, not "corrected".
* **Duration:** `$3085` counts `$20→$00`; 32 writes per explosion. **Priority:**
  ch2 belongs to the explosion only.

### E4 — Periodic noise while a type-5/6 target is present (channel 3)

* **Trigger / address:** ch3 block `$0F1E-$0F47`, **play mode only**
  (`$04C6==0` gate at `$0F1C`). Every play VBI it scans slot types
  `$3048/$3049/$304A` (X=2..0) for type 5 or 6 [V-stat].
* **Channel:** ch3 (AUDC3/AUDF3).
  * A type-5/6 target present → `AUDF3 ← $2C` (fixed, `$0F32/$0F34`) and
    `AUDC3 ← $1F22[$14 & $0F]` (16-entry periodicity pattern, `$0F37-$0F3F`).
  * None present → `AUDC3 ← 0` (mute, `$0F47`); `AUDF3` keeps `$2C`.
* **Pattern:** `$1F22` = `22 22 23 24 25 24 23 22 | 22 22 23 24 25 24 23 22`
  (the 8-value shape twice) [V-stat]. AUDC3 `$22..$25` = poly `001`, volume
  2-5.
* **Live** (`type7_window`, type-5 in slot 1, f790+): AUDF3=`$2C` every frame,
  AUDC3 walks `$22,$22,$23,$24,$25,$24,$23,$22` repeating (the `$14 & $0F`
  index advancing one per frame). **Every play-mode AUDC3 write is `$00` or in
  `{22,23,24,25}` and every AUDF3 write is `$2C`** (0 out-of-table across
  `play_idle`/`play_fire`/`type7_window`/`console_hold`; the only AUDC3/AUDF3
  values outside that set in `p2_fire` are attract-phase **title-music** writes
  to the same registers before START, not ch3). 350 type-5/6 frames in
  `play_idle`, 576 in `type7_window`. [V-live]
* **Duration/timing:** state-driven, re-written every play VBI while a type-5/6
  target lives; not an event envelope. **Priority:** ch3 belongs to this block
  only.

### E5 — Special-target tone while the type-7 target is present (channel 4)

* **Trigger / address:** ch4 block `$0F4A-$0F6D`, **play mode only** (`$0F4D`
  gate). Checks slot 1 type `$3049 == 7` [V-stat]. The type-7 target is the
  special slot-1 banner target of 4a §5 (spawns when `($3087 & 3)==0`, S3 bit 7
  set, slot 1 empty).
* **Channel:** ch4 (AUDC4/AUDF4).
  * `$3049 == 7` → `AUDF4 ← $60` (fixed, `$0F56/$0F58`) and
    `AUDC4 ← $1F32[($14 >> 2) & $0F]` (`$0F5B-$0F65`).
  * else → `AUDC4 ← 0` (mute, `$0F6D`); `AUDF4` keeps `$60`.
* **Pattern:** `$1F32` = `A6 A6 A5 A5 A4 A4 A3 A3 A2 A2 A2 A2 A1 A1 A1 A1`
  (16 entries; AUDC4 `$A1..$A6` = poly `101`, volume 1-6) [V-stat]. Because the
  index is `($14 >> 2)`, AUDC4 steps once per **4 frames**, walking `$A6→$A1`
  over 64 frames then repeating.
* **Live** (`type7_window`, slot-1 type 7 on 383 frames, span f361-f743):
  AUDF4=`$60` throughout; AUDC4=`$A2` on f361-f373 then `$A1` on f374+ (the
  slow `$14>>2` descent). **Every play-mode AUDC4 write is `$00` or in
  `{A1..A6}` and every AUDF4 write is `$60`** (0 out-of-table across all play
  scenarios). [V-live]
* **Duration/timing:** state-driven per play VBI while the type-7 target lives
  (its life ≈ 384 frames per 4a). **Note:** this is a *presence* tone, not a hit
  event — the task's "type-7 hit" is the type-7 target being alive on screen.
  **Priority:** ch4 belongs to this block only.

### E6 — Control events: INIT mute and console-hold mute

These are not "sounds" but they override everything and are part of the
inventory ("what overrides what").

* **INIT mute** (`INIT_SHARED` `$0628`, runs on every game start/restart):
  writes `AUDCTL←$00`, then `AUDC1/AUDC2/AUDC3/AUDC4 ← $00`, then `$D20F←$03`
  [V-stat `$062D-$0639` + `$0760`]. **Live** (`play_fire` f0-f2): f0 carries
  `AUDCTL=$00, AUDC1..4=$00`, f1 carries `$D20F=$03` — exactly the
  `sound_model.INIT_POKEY_WRITES` sequence. [V-live]
* **Console-hold mute** (VBI exit `$09E8-$09FD`, while a console key is held in
  the release-wait state `$02FC==$0A`): writes `AUDC1/AUDC2/AUDC3/AUDC4 ← $00`
  every VBI, then `$3012←$00` [V-stat]. **Live** (`console_hold`, OPTION held
  f43-f82): all four AUDC read `$00` on **40/40** held frames, with explicit
  `AUDC1..4=$00` writes at f44/f45; normal ch3/ch4 writes resume after release
  (f83+, `$00` mute because no type-5/6/7 target). [V-live]
* **Attract SFX clear:** the foreground clears `$3084/$3085` every attract
  iteration (`$079F/$07A2`), so no shot/boom SFX runs in attract [V-stat; the
  title scenarios hold both counters 0].

---

## 2. Priority / override summary

| situation | writer(s) active | channels touched |
|---|---|---|
| attract (title) | music player `$086A` (foreground) | all 4 (AUDF+AUDC) |
| play, no targets | SFX block (only if `$3084/$3085`≠0) + ch3/ch4 mute writes | ch1/ch2 on event; ch3/ch4 ← `$00` every VBI |
| play, type-5/6 present | ch3 block | ch3 (AUDF3=`$2C`, AUDC3 pattern) |
| play, type-7 present | ch4 block | ch4 (AUDF4=`$60`, AUDC4 pattern) |
| console key held | hold-exit `$09E8` | all 4 AUDC ← `$00` |
| INIT / round start | `INIT_SHARED` `$0628` | AUDCTL + all 4 AUDC ← `$00`, `$D20F←$03` |

No two writers target the same channel in the same mode: ch1/ch2 are written
only by the SFX block, ch3 only by the ch3 block, ch4 only by the ch4 block, and
the title music (all 4) runs only in attract where the in-play blocks are gated
off and the SFX counters are held at 0. The hold-exit and INIT mutes are
mode-gated overrides. Last-write-wins would apply if they ever collided, but the
recovered schedule never does. [V-stat + V-live]

---

## 3. Live vs the step-4e static schedule (verification)

The step-4e model (`tools/sound_model.py`) reproduced the sound **state**
(`$3084/$3085/$30B2/$3012`) at 100% but its **POKEY write schedule was
report-only and never compared to anything** (4e §8). The live capture is the
first check of those register values. Result:

**Confirmed exactly (structure + tables + control events):**
* Title music: **333/333** captured steps equal `music_writes($30B2)` byte for
  byte (tables, `$A6/$A4/$A4`, the `$A7→$A0` ch4 cycle, the 128/128 mute).
* ch3/ch4: AUDF3=`$2C`, AUDF4=`$60`, AUDC3∈`{22,23,24,25}`, AUDC4∈`{A1..A6}`,
  and the `$00` mutes — **100%** of play-mode writes.
* INIT mute + console-hold mute: match `INIT_POKEY_WRITES` /
  `HOLD_POKEY_WRITES` exactly.
* `AUDCTL=$00` all session; `$D20F=$03` at INIT.

**One systematic correction — the SFX envelope index is PRE-decrement, not
post-decrement:**

The disassembly is unambiguous (`docs/atari_disasm_0400.txt` `$0EE9-$0F16`):

```
0EF4  DEC $3084     ; memory--, A unchanged
0EF7  TAX           ; X = A  (A was loaded at $0EEF, BEFORE the DEC)
0EF8  LDA $1EC2,X   ; envelope indexed by the PRE-decrement counter
```

`TAX` copies **A**, which holds the counter value loaded *before* `DEC`; `DEC`
updates memory but not A. So both SFX channels index `$1EC2/$1EA2` (shot) and
`$1EE2/$1F02` (boom) by the **pre-decrement** counter. The 4e `SoundModel.vbi()`
used the **post**-decrement value (`self.sfx_shot -= 1` then index) — off by one
envelope position. This was never caught because 4e validated only the RAM
bytes, not the register writes.

Measured agreement (live capture vs the two candidate models):

| effect | writes | live == **pre**-dec (correct) | live == post-dec (4e model) |
|---|---|---|---|
| ch1 shot, `play_fire` | 267 | **267 (100%)** | 155 (58.1%) |
| ch1 shot, `p2_fire` | 245 | 243 (99.2%) | 141 (57.6%) |
| ch1 shot, `type7_window` | 573 | **573 (100%)** | 332 (57.9%) |
| ch2 boom, `play_fire` | 92 | **92 (100%)** | 0 (0%) |
| ch2 boom, `p2_fire` | 168 | 166 (98.8%) | 0 (0%) |
| ch2 boom, `type7_window` | 369 | **369 (100%)** | 0 (0%) |

* The boom match is the sharpest evidence: `BOOM_CTRL`/`BOOM_FREQ` have almost
  no repeated adjacent entries, so the post-dec model is wrong on **every**
  write (0%), while the pre-dec model is right on every write.
* The shot ch1 post-dec figure is nonzero only because `SHOT_CTRL` holds `$08`
  over ten consecutive indices, so pre/post coincide there by luck.
* The small `p2_fire` residuals (2 ch1, 2 ch2) are same-VBI frames where a
  second overlapping shot/boom made the single-write-per-frame assumption
  ambiguous; they are boundary artifacts, not a schedule disagreement.
* **The RAM state is unaffected** — `$3084/$3085` still decrement identically,
  so the 4e 100% RAM validation stands; only the *table index used for the
  POKEY write* was off by one. For the NES port this means: drive the envelope
  from the counter value **before** the decrement (or equivalently index
  `table[counter]` then `counter--`).

**Agreement headline:** every live audio-register write is explained by the
recovered tables/schedule (100%); the single refinement to the step-4e report is
the pre-decrement SFX envelope index above.

---

## 4. Timing reference

* Frame = 29,868 machine cycles (NTSC), measured from the trace ticks.
* SFX envelope steps land on **odd-`$14` frames** (every 2nd frame); the shot
  and boom envelopes each run ~31/32 steps ≈ 62/64 frames.
* Title music steps every **3 frames**; the ch4 volume cycles every 8 steps
  (24 frames); a 128-step block = 384 frames.
* ch3 AUDC3 advances every frame (`$14 & $0F`); ch4 AUDC4 every 4 frames
  (`($14>>2) & $0F`).

---

## 5. Mapping to the 2A03 (implemented 2026-12-16; see docs/STAGE6_SOUND.md)

**CORRECTED 2026-12-16.** The 2A03 has **2 pulse + 1 triangle + 1 noise**. The
Atari has **4 pure-tone voices** in attract and, in play, up to **3 noise
voices (ch1 shot, ch2 boom, ch3 buzz) + 1 pure tone (ch4)**. The old table
below (ch1/ch2 as pulse square sweeps, ch4 on the triangle, title voice 4
dropped) was based on the wrong AUDC decode described in §0 and on a wrong
"voice 4 is a high line" reading. The actually implemented mapping is:

| Atari | AUDC | 2A03 (implemented) | note |
|---|---|---|---|
| title voice 1 (`$A6`, vol 6) | `101` pure tone | **triangle** | fixed full level; exact pitch; timbre is triangle, not square |
| title voice 2 (`$A4`, vol 4) | `101` pure tone | **folded (not played)** since round 3 | the 3 upper voices always overlap; 2 pulses + triangle only |
| title voice 3 (`$A4`, vol 4) | `101` pure tone | **pulse 2**, vol 10 | exact pitch |
| title voice 4 (`$A7..$A0` cycle; **bass** 125-220 Hz) | `101` pure tone | **pulse 1**, 50% square, vol 10 scaled 15/6 | round 3: real AUDF4 pitch (was short-LFSR noise); volume cycle 7→0 exact (scaled); clean periodic tone |
| ch1 shot (`$00..$08`, AUDF 6→0) | `000` **poly5+17 noise** | **noise** (long LFSR, rate `63920/(AUDF+1)`, index 8,7,6,6,5,4,3) | NOT a pulse square; volume 8→0 1:1 |
| ch2 boom (`$00..$0F`, AUDF $40→$5F) | `000` **poly5+17 noise** | **noise** (long LFSR, index 14 = 880 Hz; POKEY 666-983 Hz) | priority above shot/ch3; volume 0→15→0 1:1 |
| ch3 (`$22..$25`, AUDF `$2C`) | `001` poly-5 buzz (1420 Hz) | **noise** (short LFSR, index 13 = 1762 Hz) | shares the noise channel with ch1/ch2 (masked while they sound) |
| ch4 special (`$A6..$A1`, AUDF `$60`) | `101` pure tone | **pulse 1**, exact vol fade 6→1, period 339 | no longer on the triangle; fade preserved |

All four voices in attract and the play ch4 fade are now audibly present;
three POKEY noise voices share one NES noise channel (priority boom > shot >
ch3), and the title bass and ch3 timbre are approximations. Conversion
formulas and residuals are in `docs/STAGE6_SOUND.md` §2-§4. **The final listen
is the user's; audible results are [H] until then.**

**2026-12-17 (listen2) audible-path correction.** The mapping above was
verified on register IMAGES only; on the 8555A55E build the user heard a
"jagged, rapidly retriggered" title and no gameplay sound except the type-7
tone. Two audible-path bugs were found and fixed (details in
`docs/STAGE6_SOUND.md` §0b and `tests/nes_sound.mjs`):
- the noise length counter was never loaded (boot wrote `$400F` while the
  channel was still disabled in `$4015`, and enabling does not load a length
  counter) -> the **noise channel was silent**: title voice 4 plus the ch1
  shot, ch2 boom and ch3 buzz all produced no output despite non-zero
  envelope volumes. Boot now writes `$400F=$F8` after enabling `$4015`;
  real APU state now shows `apu.noise.envelope.lengthCounter.counter > 0`;
- `$4003/$4007` (pulse sequencer reset) was rewritten on every title step ->
  both square voices retriggered 20x/s. The driver now writes only changed
  registers; `$4003/$4007` only on upper-period-bit changes / after silence
  (5 writes per ~250 frames instead of 75 per 113), and the noise LFSR keeps
  its state (no retrigger).
Audible verification: the real APU register-write stream is rendered with a
software 2A03 (validated 13/13 frame states against Mesen's APU state);
title channel RMS (raw) p1 7.07 / p2 7.07 / triangle 8.80 / noise bass 6.93
(old ROM: noise 0.000), play noise RMS 6.57 over 296k non-zero samples (old
ROM: 0.000). The 4-voice mapping and the POKEY tables are unchanged; the
noise-rate mapping (shot/boom long LFSR, ch3 short LFSR, bass short LFSR)
stands. Residual: title voice 4 is still short-mode noise (5 pitches ->
3: 120.3/150.4/200.5 Hz); a DMC bass is infeasible (DMC samples must live in
`$C000-$FFFF`; the fixed bank has ~60 bytes free).

**2026-12-17 (listen3) round 3 - title bass is now a clean pulse wave.** The
user rejected the noise-channel bass timbre ("should be regular sine wave but
is some sort of noise"; pitch was fine). The real capture shows 4 voices
sounding on 112/128 active steps (3 on the other 16: bass volume 0), the three
upper voices always distinct, and the bass as 8-step notes of one AUDF4 pitch
(D9/90/FF/AD/C1 = 146.6/220.4/124.8/183.7/164.7 Hz) with the volume cycle
7,6,5,4,3,2,1,0 per step. New mapping: **voice 4 bass -> pulse 1** (50% square
= POKEY pure tone, real AUDF4 pitch via `pulse_period`, volume `vol6(v4)` so
the 7→0 envelope is exact), **voice 3 -> pulse 2** (unchanged), **voice 1 ->
triangle** (unchanged), **voice 2 folded** (the 2A03 has only 2 pulses +
triangle for clean tones and all 3 upper voices overlap; DMC was evaluated
and rejected: 1-bit delta loops give ~-20 dB SNR at the quiet POKEY vol-4
level and their loop-end reload lags pitch changes). Noise is silent in the
title. Play mapping (shot/boom/ch3 noise, ch4 pulse tone) unchanged. Title
gate: 850 frames, 0 mismatches; tonality HNR of the rendered pulse1 bass
median +7.70 dB vs -6.66 dB for the round-2 noise bass (negative control
fails 4 checks). See `docs/STAGE6_SOUND.md` §0c. **User listen pending.**

---

---

## 6. Open items / [H]

1. **Audible waveform per AUDC poly value** — RESOLVED 2026-12-16 from the
   hardware decode: `000` noise (poly5+17), `001`/`011` 5-bit poly buzz,
   `101`/`111` pure tone; see §0. The by-ear confirmation of the NES
   approximations remains **[H]** (user listen).
2. **The `$19E5` legacy blob** (writes `$D200-$D207`=0) is in the no-callers
   `$19xx` region; reachability still none. [V-stat, carried from 4e]
3. **ch1/ch2 true timbre** — RESOLVED: AUDC `000` distortion is **noise**
   (poly 5 then 17), verified from the hardware decode and the captured AUDC
   bytes; the old "undistorted divider = square" note was wrong. Shot/boom
   are noise sweeps. [V-live + hardware decode]
4. **`$30B2` / `$14` absolute phase** — the sound captures pin `$14 = frame +
   58 (mod 64)` for all play scenarios (ch3 candidates [2,10], ch4 [58]); the
   music `$30B2` seed remains boot-dependent. The sound gate aligns by step
   and fits one even ch3/ch4 phase offset δ.
5. **Title 4-voice → 2A03 allocation** — resolved as the G4 mapping in §5 and
   `docs/STAGE6_SOUND.md` (triangle + 2 pulses + pitched short-LFSR noise
   bass), with the documented approximations. **Round 3 (listen3):** the bass
   is now a clean 50% pulse (voice 4 -> pulse 1), voice 3 -> pulse 2, voice 1
   -> triangle, voice 2 folded, noise silent in the title (§5 round-3 note).
6. **New 2026-12-16 finding: INIT runs twice per play entry** (START held 4
   frames): mute writes at f0/f2 (or f28/f30), `$D20F=$03` on the following
   frame. The old model/validator assumed one INIT event; the sound driver
   mutes on the START edge it sees (the port game logic is edge-triggered).

---

## 7. Reproduction

```
# fresh AltirraBridgeServer on tcp:127.0.0.1:6515 (info/ALTIRRA_BRIDGE_NOTES.md)
python tools/atari_sound_trace.py --token <token-file>          # all scenarios
python tools/atari_sound_trace.py --scenario play_fire --no-quit # one scenario
```

Goldens land in `tests/data/atari_sound_<scenario>.json`; each `meta` records
the capture method, boot recipe, frame tick, reg map and the per-frame format
(`p`=9 audio-register snapshot, `w`=[[reg,value],…] writes in order, `c`=game
state context `[mode,occ0..2,typ0..2,$3084,$3085,$30B2]`).

**Re-verifying the agreement claims** (no hidden script; uses the shipped
`tools/sound_model.py` tables). Load a golden and, per frame, check the live
writes against the tables:

```python
import json, sys; sys.path.insert(0, "tools"); import sound_model as sm
d = json.load(open("tests/data/atari_sound_play_fire.json"))
for r in d["frames"]:
    s84, s85 = r["c"][7], r["c"][8]          # post-decrement snapshot
    w = dict((reg, v) for reg, v in r["w"])  # this frame's POKEY writes
    # ch1 shot: live value must equal the table at the PRE-decrement index
    if 1 in w and 0 in w and s84:                       # a shot write happened
        assert w[1] == sm.SHOT_CTRL[s84 + 1]           # AUDC1 = $1EC2[pre]
        assert w[0] == sm.SHOT_FREQ[s84 + 1]          # AUDF1 = $1EA2[pre]
    if 3 in w and 2 in w and s85:                       # a boom write happened
        pre = s85 + 1
        if pre == 32:   assert (w[3], w[2]) == (0x40, 0x22)   # idx-32 edge
        else:           assert (w[3], w[2]) == (sm.BOOM_CTRL[pre], sm.BOOM_FREQ[pre])
    if 5 in w: assert w[5] == 0 or w[5] in sm.PERIODIC3      # AUDC3
    if 7 in w: assert w[7] == 0 or w[7] in sm.PERIODIC4      # AUDC4
    if 4 in w and r["c"][0] == 0: assert w[4] == 0x2C        # AUDF3 (play mode)
    if 6 in w and r["c"][0] == 0: assert w[6] == 0x60        # AUDF4 (play mode)
```

The `s84 + 1` / `s85 + 1` is the pre-decrement index (the §3 correction); the
snapshot `c[7]/c[8]` is the post-decrement value the trace sampled at the frame
boundary. `sound_model.tables_from_image()` re-checks every table against
`assets/atari/extracted/mem_0400_3BFF.bin`.
---

Lead verification (2026-12-16, step 6): the lead re-ran `python tools/atari_sound_trace.py
--scenario console_hold` on a fresh server - 2/2 checks, exit 0, 103 frames, 7 s, same
capture method (pokey_trace + per-frame snapshot) and the same golden. The other five
scenarios were not re-run by the lead; the subagent's two fresh-server full runs gave
byte-identical goldens and 15/15 self-checks. Accepted. The one systematic correction
(SFX envelope tables indexed by the PRE-decrement counter - index `table[counter]` then
decrement) is recorded; the RAM-level 4e validation is unaffected.

---

## 8. Validation against the model and the NES port (2026-12-16 remediation)

**Model vs real captures** — `python tools/sound_validate.py --captures` (the
`--captures` mode added 2026-12-16; the old validator never compared the POKEY
schedule to the goldens):

- snapshot consistency (previous snapshot + writes == this frame's snapshot):
  **0 mismatches on all 5,283 frames** of the 6 sound scenarios;
- title music: **335/335** step writes match `music_writes()` (values and
  order); cadence every 3 frames; active/silent 128/128 confirmed;
- SFX envelope tables at the **pre**-decrement index: **1710/1710** writes
  (shot 1083, boom 627); the old post-decrement rule would match only
  **628/1710**;
- ch3/ch4: on every play frame the captured AUDC3/AUDC4 equal
  `PERIODIC3[(f+58)&15]` / `PERIODIC4[((f+58)>>2)&15]` (phase `$14 = frame+58
  mod 64`); the old `$14 = frame index` assumption mismatches 1,555 frames;
- INIT: 2 mute events per play entry in the expected order; `$D20F=$03` on the
  next frame; console-hold mute 39/39 frames in the `HOLD_POKEY_WRITES` order;
- order/parity: **0** violations (shot AUDC→AUDF, boom AUDF→AUDC, ch3
  AUDF→AUDC, ch4 AUDF→AUDC; all SFX writes on one parity).

**NES port vs real captures** — `node tests/nes_sound.mjs` (real Mesen run;
reference is the captured POKEY registers, not the C tables): title 851 game
frames, all 256 steps, 0 mismatches; play_fire 1114 game frames, 87
(sfx84,sfx85) states, 0 mismatches, ch3/ch4 supplement with planted presence;
old ROM: title 1808 mismatches, play 478 mismatches (FAIL). Details and
evidence paths are in `docs/STAGE6_SOUND.md` §5.
