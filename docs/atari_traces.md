# Seawolf II — live per-frame traces (Stage 1 step 3)

Runner: [`tools/atari_trace.py`](../tools/atari_trace.py) · first half produced 2026-12-15 by
subagent `s1-trace-a2` (successor of `s1-trace-a`, which wrote the tool but never completed a
run); **second half (§8) added the same day by `s1-trace-b`**: round end by natural expiry,
the bonus branch, the high score and a second START. 11 scenarios, 22,071 recorded frames.
**Lead verification (2026-12-15):** a full `--scenario all` run on a fresh server by the lead
re-passed 54/54 checks, 8/8 scenarios, exit 0 in 372 s; all 18 PNG sha256s match; the
`RELOAD` label lives at `$05B4` on exactly the lock frames (`$303F != 0`); the rank-row
re-point frame, the spawn/drift/shift frames and the `$300F` discriminator reproduce.
Fixed by the lead: `findings.rank_row_change_frames` listed the rank change one frame early
(`frames_total - 1`, reported `[]` because the loop only ran after the press sequence) —
it is now built from the tick-indexed `rank_row_events` (0-based frames, `[[85, old, new]]`).
Every scenario starts from a **fresh boot** exactly like step 2 (NTSC config, `fresh()`,
`boot(XEX)`, 320-frame wait, ready check: `$04C6=1`, `$3000=1`, VVBLKD=`$0965`,
`$3087=$99`, `$3088=$00`) and is driven with **real input only** (`a.joy`/`a.consol` — no
pokes, no forced state, no state_load). If a state cannot be reached with real input the
scenario reports the live evidence and fails instead of faking it.

Reproduce (a fresh `AltirraBridgeServer` is required for every run — see §7):

```powershell
python tools/atari_trace.py --scenario all --token <token-file>
```

Outputs (22,071 recorded frames + 3,520 boot-wait frames, 83/83 checks, ~21 min/run;
the last three scenarios are the second half, §8):

| Scenario | Recorded frames | Checks | JSON (size) | Screenshots |
|---|---|---|---|---|
| `title_attract` | 400 | 8/8 | `atari_trace_title_attract.json` (50 KB) | boot, end |
| `title_option` | 400 | 5/5 | (43 KB) | pre_key, post_key |
| `title_select` | 400 | 3/3 | (47 KB) | post_key |
| `play_idle` | 413 | 7/7 | (52 KB) | start, end |
| `play_fire` | 713 | 10/10 | (128 KB) | first_shot, reload_lock, end |
| `play_move` | 613 | 7/7 | (76 KB) | after_left, after_right, end |
| `p2_fire` | 641 | 9/9 | (145 KB) | start, end |
| `attract_timeout` | 4,400 | 5/5 | (351 KB) | boot, reinit, end |
| `round_idle_expiry` (§8) | 6,004 | 10/10 | (516 KB) | start, pre_expiry, return, end |
| `bonus_two_player_highscore` (§8) | 7,855 | 15/15 | (1,443 KB) | start, return, after_second_start |
| `start_during_play` (§8) | 232 | 4/4 | (66 KB) | before_second_start, end |

Files: `tests/data/atari_trace_<name>.json` + `shots/recon/atari_trace_<name>_<label>.png`
(sha256 recorded in each JSON). Evidence tags: **[V-live]** measured this run ·
**[V-stat]** disassembly `docs/atari_disasm_0400.txt` · **[H]** hypothesis, needs more.

## 1. Trace format (documented in each JSON's `meta`, restated here)

- `meta.frames` = list of per-frame records, indexed from 0. **Record 0 carries
  `"full": {region: [bytes…]}` for every region; every later record carries only the
  bytes that changed** as `{region: {offset_decimal: value}}`; an absent region in a
  record means unchanged. Reconstruction = start from record 0, apply each record's
  diffs in order (this is what `atari_trace.py`'s `region_history()` does and what the
  checker scripts use; the two-run determinism check below verified it).
- One compact JSON per scenario (no pretty-printed per-frame blobs); JSON separators
  `,`/`:`; typical 43-145 KB (the 4,400-frame scenario: 351 KB).
- `meta` also holds: scenario/description, `generated_utc`, XEX name+sha256, `video`
  (ntsc), boot recipe string, `frames_captured`, the **frame-indexed `input_timeline`**
  (each `{frames, joy, fire, consol, action}` — the recipe was replayed exactly), the
  sampling note (§3), `checks_passed`.
- `checks`, `findings`, `hw_samples`, `screenshots`, `frames` are the payload.

### Regions captured per frame

| Region | Addr | Len | Content |
|---|---|---|---|
| `os` | `$04C0` | `$10` | scores/mode `$04C6`/player `$04C7`/best/timeout `$04CC-$04CD`/level `$04CE` |
| `blk` | `$3000` | `$B3` | game block `$3000-$30B2`: scroll tab `$3008-$3015`, shot life `$3023-$302A`, missile X `$302B-$302E`, P1 shot-X shadow `$302F-$3032`, boat X `$303B-$303E`, reload lock `$303F`/ammo `$3041-$3042`, targets `$3045-$3062`, `$3084/$3085` SFX counters, timer `$3087-$3089`, player X `$308D/$308E`, collision-shadow `$3095-$309C`, bonus threshold `$30AE/$30AF`, screen flags `$30B0/$30B1`, music step `$30B2` |
| `disp` | `$0500` | `$100` | `$0500-$05FF` incl. the DL copy window `$051F-$0562` (LMS pointers of the 16 HSCROL rows, page-flip strip `$053A-$054B`) |
| `scr` | `$2500` | `$B00` | screen RAM `$2500-$2FFF` (title double-buffers, rank row `$2EB8-$2EBF`, target cells, HUD rows) |
| `dli` | `$15AC` | `$0C` | `$15AC-$15B7`: palette source `$15AC-$15AF` + the VBI-mixed tables `$15B2-$15B7` (written every VBI `$0979-$0990`; DLI reads `$15B2/$15B3/$15B5-$15B7`) |
| `colt` | `$1F6A` | `$0C` | `$1F6A-$1F75`: DLI colour-source bytes read at `$1429/$143E/$1456/$1480/$1489/$13FD` |
| `zp` | `$004E` | `$80` | `$004E-$00CD`: palette masks `$4E/$4F`, scratch `$C0-$C8`, title/bonus pointers `$CA-$CD` |
| `pmgmem` | `$3300` | `$500` | PMG shape memory `$3300-$37FF` (the game-built lane masks) |

Per-row DLI/palette/HSCROL/CHBASE **events** (the mid-frame raster schedule) are not in
these traces by design; the Stage 0 tools already produced the live event table
(`tests/data/atari_raster_events.json`, `atari_raster_{title,play}.json`) and step 3 adds
the per-frame *state* that drives them: the counters/tables every DLI band reads
(`$3008-$3015`, `$15B2-$15B7`, `$1F6A table`, `$05B4 HUD row`), all DL bytes, and the
screen RAM. `hw_samples` (boundary + event frames, not per frame) record
`gtia/pokey/pmg/antic` snapshots — see §3 for the readback caveat.

## 2. Scenario recipes and findings (frame → event)

All frame numbers below are `frames_total` indices **after** the 320-frame boot wait.

**`title_attract`** (no input, 400 frames). `$04C6` stays 1; timeout
`$04CD:$04CC` `$8D$DE → $8C$4F` (−399/400 frames, 1 VBI decrement per frame, `$099D-$09AD`);
`$307B` static `$9F` (DEC site `$0B58` needs the mode-0 path); `$CA-$CD` stay `$0000`;
`$3084/$3085` stay 0 (attract clear `$079F/$07A2`); music step `$30B2`: 134 distinct
values; screen RAM changed on only 3 frames, max 14 cells (title page is static; the
demo-target diff clusters `$27BE-$2855` are pre-baked in the file image); some frame's
DL bytes change on 104 frames while the `$053A-$054B` page-flip strip stays identical.

**`title_option`** (OPTION at frame 60: press 4 f + hold-check 20 f + release 4 f;
toggle `00→01` with **3-frame** latency, 0 extra toggles while held).

| Frame | Event |
|---|---|
| 0 | rank row `$2EB8-$2EBF` = `ADMIRAL ` (init value measured) |
| 60 | OPTION key applied |
| 63-64 | `$04CE` flips to 1 |
| **85** | **rank row re-points: `21242D2932212C00` → `252E3329272E0000` = `ENSIGN  `** — index into the per-frame `frames` list (lead-verified: the rank changes on the frame right after the `$04CE` flip; `rank_row_events` uses the same 0-based frame index) |
| 85-400 | `$307B` still `$9F`, `$CA-$CD` still `$0000`, `$30B0/$30B1` never set |

**`title_select`** (control: SELECT at frame 60). `$04C7 → 1` (3-frame latency). Rank row
stays `ADMIRAL ` (1 event = boot value); `$307B`/`$CA-$CD` unchanged — the OPTION, not
SELECT, re-points the rank line.

**`play_idle`** (START press 4 f/release 4 f, 5 settle, 400 idle frames). `$04C6=0`
latency **1 frame**; `$3088` changed on 399/400 frames (end `$3087=$93`,
`$3089=$06`); attract timeout stays `$00`; scores stay `$00×6`. First non-zero target
type per slot: `$3047=f59`, `$3045=f79`, `$3046=f172` (RNG/throttle-spawned, `$0B1E/A`
`$14`-gated — no fixed cadence). Boat drift: `$303B-$303E` `$41/$49/$BF/$C7` at
**f198** (i.e. +1/+1/−1/−1 from the `$40/$48/$C0/$C8` init, once per 256 frames,
`$11C4-$11CD`). HSCROL counter change counts over the window: `$3008` 254, `$3009` 206,
`$300A` 177, `$300B/C/D` 100 each; player-row counters **`$300F/$3010`: 0 changes**
(idle → static; anchors the FEASIBILITY [H] "player-0 row = `$300F`" mapping).

**`play_fire`** (START, port-0 fire held 700 frames). Shot spawns at
`f13,46,79,112 | 297,330,363,396 | 581,614,647,680`: 33-frame magazine cadence, 4-shot
magazines, auto-refire while held; `$3041`: `03,02,01,00` per magazine; reload lock
`$303F=$98` set at f112 (4th shot) and re-locks at every 4th shot. Frames→events:

| Frame | Event |
|---|---|
| f13 | first shot (PMG built per player lane; `$3300-$37FF` diff count recorded) |
| f112/396/680 | 4th shot → `$303F=$98`; **`RELOAD` codes written to `$05B4-$05B9`** |
| f226 | hit on slot 0: type `$3048→08`, dir→00, timer 8→7, sfx `$3085=$20`; score BCD `00/00→00/03` == table `$11D5`[04] = `03`; shadow `$3095`: `0→04`, cleared f227 |
| f233/241/249 | explosion states: `09` / `0A` / despawn (+7/+15/+23 offsets — step-2 values reproduced) |
| f297-… | new magazine after lock expiry (`296` is the frame the `RELOAD` string disappears) |
| f365 | shadow `$3096`: `0→08`, held high until f372, cleared f373 — **no hit, no score change** |
| f607 | shadow `$3098`: `0→08`, cleared f608 — **no hit** |

**RELOAD-label display path** (open in step 2): the string `RELOAD` is not in screen RAM
in any frame; the screen codes `32 25 2C 2F 21 24` ("RELOAD", code = ascii−`$20`) are at
**`$05B4-$05B9` and only there**, present exactly on lock frames (f112/396/680…, absent
otherwise), + screenshot-visible while locked. Static path [V-stat `$1181-$11BC`]: every
VBI the two-pass loop writes 6 bytes per player from the `$1214` table to `$05B4-$05B9`
(player-0 row; `$05C1-$05C6` = player 1 — the P1 window is [H], the P0 window is
[V-live]); while the player's reload lock `$303F` is non-zero the table byte is chosen
with `Y=$25` (the RELOAD spelling), otherwise from ammo `Y=(ammo<<3)+5`. Which DL row
renders that buffer on screen is still [H] (candidate: a low-memory LMS row; the 16
scrolling rows all point at `$27xx-$2Cxx`). The step-2 statement "HUD shows RELOAD while
locked" is confirmed for the label [V-live, screenshot]; the write path is now traced.

**`play_move`** (START; left 100 / right 200 / centre 100 / left 80 / right 80 / centre 40
= 600 f + 13 f start/settle). `$308D` first moved **1 frame** after the left-hold start
(base `$60`); left clamp `$37` (55), right clamp `$C8` (200), both monotonic in the
right direction; end `$C8` after the back-and-forth; `$308E` stayed `$A0` (port 0 only).
Counter activity per segment (change counts):

| Segment | `$3008` | `$3009` | `$300A` | `$300B` | `$300C` | `$300D` | **`$300F`** |
|---|---|---|---|---|---|---|---|
| left 100 | 33 | 0 | 27 | 25 | 25 | 25 | **40** |
| right 200 | 171 | 140 | 100 | 50 | 50 | 50 | **145** |
| centre 100 | 50 | 66 | 50 | 25 | 25 | 25 | 0 |
| left 80 | 40 | 0 | 15 | 20 | 20 | 20 | **80** |
| right 80 | 40 | 80 | 2 | 20 | 20 | 20 | **80** |
| centre 40 | 20 | 18 | 40 | 10 | 10 | 10 | 0 |

The **only** counter that changes during player motion and is silent when idle-at-
centre is **`$300F`** (all other counters also move in the centre segments — target rows
keep scrolling). This is the live discriminator for the player-0 HSCROL row; player-1 row
(`$3010`) stays static while no port-1 stick activity. LMS pointers change on 369/613
frames (row patching per spawn); boat drifted at f198/f454 (256-frame period).

**`p2_fire`** (SELECT 4/20/4 → `$04C7=1`; START; then fire held on **both** ports 600 f).
Port-1 path confirmed live: P1 shots occupy slots 4-7 (`$302B`-X refs + `$3042`), spawn
on the same cadence as P0 (f41/74/107/140 …), `$3041`/`$3042` tick together
(`03,02,01,00`), both reload locks seen (`$303F`, `$3040`), scores interleave per player
byte-pair (P0 `$04C0/$04C2/$04C4`, P1 `$04C1/$04C3/$04C5`): f166 `…02→03` (P0 +3, shadow
`$3096` one-shot), f188 `…03→03/03` P1 +3 (shadow `$309B`, one-shot), f410 P0 `03→08`
(+5, shadow `$3097`, one-shot). `$308E` stayed `$A0` (no port-1 stick input).

**`attract_timeout`** (4,400 f, no input). `$04CD:$04CC` jumps `$7F$FE → $8F$00` at
**frame 3,554** = INIT_ATTRACT re-entry; `$04C6` stays 1, `$3087` stays `$99` on all
frames (allowing `$00` on the re-init frame only — see §7), best score `$04C8-$04CA`
unchanged `[0,0,0]`, and no page-level screen change (≥192 cells) except near the re-init
(there is none). Mechanism [V-stat `$07A8-$07B7`]: the foreground restarts when the high
byte `$04CD` ∈ `$01-$7F`; from the `$8F00` init the window first opens after ≈3,841
decrements (≈64 s NTSC) — **refines** the "~4096 frames ≈ 68 s" figure in
`atari_symbols.md` §5.1.

## 3. Capture semantics and known caveats

- Sampling point is after the 1-frame gate, i.e. after the frame was displayed and its
  deferred VBI (`$0965`) ran (`frame(n)` semantics, `ALTIRRA_BRIDGE_NOTES.md`): captured
  state = post-VBI state of the same frame. On the attract re-init frame the sample can
  land between INIT_SHARED's `$3000`-page clear (`$064C`) and the `$3087=$99` re-arm
  (`$076A`), which is why `$3087` may read `$00` there (observed once in a pre-fix run);
  the check tolerates `$00` **only** on the re-init frame.
- Altirra's register readback limitation: `gtia()/pmg()` position readback returns `$00`
  even mid-play (verified at the f226 hit sample) even though HPOSP0-3 carry the boat
  X. PMG positions in this trace therefore come from the RAM copies
  (`$302F-$3032` shot X, `$303B-$303E` boat X) and per-frame `$3300-$37FF` shape memory;
  shapes/positions are reconstructable, the *live Y positions* are not. `hw_samples`
  still record the readback (`$00`) as evidence.
- `$3095-$309C` shadow: values 04/08 (~bit 2/bit 3) appear both on hit frames (f226:
  `04`, one-shot at the consumed slot) and on non-hit frames (f365: `08` held 8 frames;
  f607: `08`, 1 frame); the scan `$0CC7-` tests mirror-bit-3 candidates (`$0CEF AND #$08`
  for the `$1F5A`-bucket ≥3 rows) so 08 is the "candidate" value; the source of the
  non-zero read inside the VBI is still open → **stays [H]** (docs/atari_states.md §4).
  The two-run determinism check covered all of it: run B reproduces every frame.
- FINDINGS payload sizes are bounded (shadow events list, offset lists ≤400) — anything
  truncated is still fully recoverable from `frames`.

## 4. Open questions from the earlier docs, answered by these traces

1. **Title rank line re-point frame + scroll-phase `$307B` event** (states §2.3 [H]):
   re-point measured at **frame 85** in `title_option` (press f60, `$04CE` flip f63-64)
   and **not** via `$307B/$0B62`: in attract `$307B` stays `$9F` and `$CA-$CD` stay `$0000`
   [V-live]. The exact writer of the re-point needs one more targeted capture
   [H: candidates `$1009-$1021` rank render or the `$04CE`-selected title buffer copy].
2. **Console-input timing shift of the attract animation** (states §2.3/§4 [H]): SELECT
   vs no-input compare — every SELECT-run screen-RAM/DL diff stays inside the no-input
   envelope (no double-buffer flags set; `$30B0/$30B1` stay 0 in attract [V-live]).
   The step-2 PNG-phase observation is not reproduced or refuted by state data; remains
   [H].
3. **`$04CC/$04CD` attract timeout semantics** (symbols §13 Q5): resolved above —
   init `$8F00`, VBI 1/frame `$099D-$09AD`, foreground window `$01-$7F` re-init via
   `JMP ($000A)`=`$0600`, re-init measured at recorded frame 3,554 on a fresh boot
   [V-live+V-stat]. (~3,841 frames from INIT, ≈64 s NTSC.)
4. **"RELOAD" HUD label display path** (states §2.2/§4): write site traced to `$11A8-$11B3`
   writing `$05B4-$05B9` every VBI from table `$1214` gated on lock/ammo; string only
   present while `$303F≠0` [V-live+V-stat]. The DL row that renders it: [H] open.
5. **`$3089` semantics** (states §4): in a fresh-play window it increments **+1 per 60
   frames** (measured 0..6 over 413 frames, `$3089=$06` at end) -> per-second counter in
   fresh play, consistent with `$1041` sitting at the `$3088` 60-frame divider; the
   step-2 outlier values (`$63` after first expiry, `$81` at attract return) are not
   reproduced in this window and stay [H] (needs the expiry scenarios' traces).
   **RESOLVED by §8.1/§8.2** (`round_idle_expiry`, `bonus_two_player_highscore`): `$3089` is
   the per-second counter of `$1041 INC $3089` — the *only* reference to `$3089` in the whole
   `$0400-$3BFF` image — cleared only by the INIT_SHARED `$3000-$30FF` block clear, i.e. it
   counts seconds of play since the last game start; `$63`/`$81` are 99/129 elapsed
   play-seconds, reproduced live (99 at the first expiry, 129 at the second).
6. **Row-scroll/HSCROL per object + `$308D` mapping** (states §5/§1): `$300F` is the live
   player-0 HSCROL-row counter (motion-correlated, idle-silent; `$3010` static for the
   still port-1) [V-live; the `$300F↔player-0` pairing stays [H]-confirmed-from-side,
   the 16-row → target-slot mapping is the Stage 0 `hscrol_rows` list].
7. **Boat drift + target spawn timing**: drift 256-frame period confirmed (events at
   f198/f454 in this window); first target spawns at f59/f79/f172 — RNG-throttled via
   `$0B1E/$0B2A`, no fixed cadence [V-live].
8. **Two-player port-1 path** (states §4 last bullet): full firing path confirmed live
   (`p2_fire`: slots 4-7, `$3042`, `$3040`, interleaved score bytes) [V-live].
9. **Hit-frame latch `$3095` source** (states §4 [H]): additional evidence above
   (04/08 values, non-hit flips, bit-3 test, readback `$00` on hit frames). Still
   unresolved; the residual evidence is recorded in the traces, not guessed.
   **Second-half evidence (§8.2):** in the two-player run all **44/44** hit frames have
   exactly one `$3095-$309C` byte going `00 → non-zero`, and that index equals the consumed
   shot slot (the `$3023-$302A` life byte dropping to 0 in the same frame) for slots 0-7 of
   *both* players; values `$01`/`$02`/`$03`/`$04` (8/17/2/13 of 40 recorded). The pairing is
   now solid [V-live]; the *source* of the non-zero read stays [H].

Also answers the `docs/atari_states.md` §4 question "exact scroll-phase frame at which the
title rank line re-points to the `$04CE` page": recorded frame **85** in `title_option`
(press f60, `$04CE` flip f63-64), with no `$307B`/`$CA-$CD` involvement [V-live].

Not addressed by this first half (no scenario reached them constructively): `$15E4-$1997`
data (§13 Q9), `$054C-$054F` DL overlap (Q6), `$2D26` copy target (Q13), `$022F`
SDMCTL (Q2), `$4E/$4F` mask provenance (Q3), `$0E/$0F/$3BFF` (Q4), `$0222` (Q10), target
struct layout (Q11), `$1F6A` consumer mapping (Q12) — these need the second half or
breakpoint probes.

## 5. Corrections to earlier docs

- `docs/atari_symbols.md` §5.1: "~4096 frames ≈ 68 s" for the timeout restart refines to
  ~3,841 frames / ≈64 s (window opens first at `$04CD`=`$7F`); mechanism statement
  unchanged [V-live].
- `docs/atari_states.md` §2.3: the re-point **frame is 85** (press f60); the `$307B`
  scroll-phase path is ruled out for the attract title (§4 above turns [H] into
  [V-live]-partial + [H] writer).
- `docs/atari_states.md` §4: `$3089` = ±1-per-60-frames in fresh play (see §4 item 5);
  the RELOAD label now has a write site but its screen path stays [H].
- Lead verification (2026-12-15): a full `--scenario all` re-run on a fresh server passed
  54/54 checks and 8/8 scenarios (exit 0, 372 s), with all 18 PNG sha256s matching the
  records; the `RELOAD` label is present at `$05B4` on exactly the frames where `$303F != 0`
  (3 magazines: 112-295, 396-579, 680-712). Lead fix to `atari_trace.py`:
  `findings.rank_row_change_frames` now mirrors the tick-indexed `rank_row_events`
  (`[[85, old, new]]`), removing the one-frame offset and the empty list.
- **Second half (2026-12-15, `s1-trace-b`, §8):**
  - `docs/atari_states.md` §4/§9.8 **`$3089`**: resolved — per-second counter, single writer
    `$1041 INC $3089`, cleared only by the INIT_SHARED `$3000-$30FF` block clear; the `$63`/
    `$81` outliers are 99/129 elapsed play-seconds (reproduced: 99 at the first expiry, 129
    at the second).
  - `docs/atari_states.md` §6.1/§6.2 frame numbers are **not** contradicted: the same recipe
    under per-frame capture puts the decisions at absolute frames 5971/7771 instead of
    5931/7731 — a +40/+41 origin shift (the trace index starts at the SELECT press, the step-2
    counter at START+5), same 1,800-frame spacing.
  - `docs/atari_states.md` §5.4/§7 **extended**: the `$3095+slot` one-shot latch and the
    best-score copy now hold for the two-player path as well (44/44 hits; `[0,0,0] →
    [0,0x81,0]`, title row `008100`).
  - **New:** a START pressed *during* play restarts the round (VBI `$09D6-$09E2` → `$0854` →
    `$0612` → fall-through INIT_SHARED `$0628`): scores cleared, `$3087` back to `$99`,
    `$30A6`/flags/threshold reset. Holding START re-runs that init **every frame** (`$3001`
    is re-incremented by the VBI and only zeroed inside INIT_SHARED at `$077E`).
  - **New:** the bonus message row (`$26C6+`) is written at the decision and persists through
    the next expiry and into attract until the following INIT_SHARED clears `$26BE-$26E5`
    (`$0672-$067A`).

## 6. Determinism (§7 quality gate) and fresh-server rule

Two independent full runs, each on a **fresh** AltirraBridgeServer (steps 5-6 of the
task): deep field-by-field diff of all 8 JSONs ignoring `meta.generated_utc` → **0 diff
fields**; all **18/18** screenshot sha256s identical between runs (and matching the
recorded per-file `sha256`). Cause and rule (states §0): the **first boot on a fresh
server** lands 1 frame later relative to INIT_ATTRACT (title PNG phase shifts by that 1
frame), so every verification run must use a fresh server — this run pair did.

**Second half (2026-12-15, `s1-trace-b`):** two more full `--scenario all` runs, each on a
fresh server (1,093 s and 1,132 s; both exit 0, 83/83 checks, 11/11 scenarios):

- run A vs run B: deep diff over all **11** JSONs ignoring `meta.generated_utc` →
  **0 differing fields**; **27/27** screenshots with identical sha256 (each also verified
  against the PNG on disk).
- run A vs the **pre-existing first-half goldens**: 8/8 JSONs **0 differing fields**,
  18/18 PNG sha256 unchanged — the second-half work does not perturb the first half.
- The ±1 first-boot phase is visible inside a single run pair: `round_idle_expiry` ends at
  frame 5944 / 6,005 recorded frames when it is the server's first boot and 5943 / 6,004
  when it runs later (§8.1). Checks use windows, and both comparison runs kept the same
  scenario order on a fresh server.

## 7. Residual concerns

- The per-frame sample point is post-VBI; a few thresholds (`$3095` shadow write order
  vs `$D000` write order inside the VBI) can only be pinned with breakpoint work, not by
  this tool (out of step-3 scope).
- `p2_fire` `findings.score_events` is capped at 20 entries; the full per-frame score
  history is in `frames` (reconstructable).
- Altirra readback quirks (positions `$00`) — see §3.
- ~46-236 s per scenario with the current 8-region/µm per-frame capture; a full-suite
  re-run at this cadence is ~6-8 min, well inside the step-3 budget.
- **Second half:** `bonus_two_player_highscore` is the largest golden (1,443 KB / 7,855
  frames, ~190 B/frame — both ports firing keeps `pmgmem` and the shot tables churning);
  its `findings.hits`/`score_events` lists are capped at 40 entries (44 exist) and are fully
  reconstructable from `frames`. The decision ordering (best copy / `INC $30A6` / re-arm /
  flags / branch) is only observable at VBI granularity — one frame carries all of it, so
  separating the steps needs breakpoints, not this tool. Scenarios that print the title page
  (`round_idle_expiry` `return`/`end`) are phase-sensitive like every attract capture: keep
  the fresh-server rule (§6). The `$3089` "single writer" claim is a whole-image byte scan of
  `$0400-$3BFF`; an indirect `STA ($x),Y` cannot be excluded that way, but no clear was
  observed in the 14,091 captured second-half frames.

## 8. Second half (2026-12-15, subagent `s1-trace-b`): round end, bonus, high score

Three scenarios put the `docs/atari_states.md` §6-§7 mechanics under the per-frame capture.
Same `TraceRunner`, same `REGIONS` and diff format, same fresh-boot + real-input rules; the
first-half scenarios, recipes and goldens are untouched (a full `--scenario all` re-run
reproduces them — §6). Second-half budget: **14,091 recorded frames** (task cap 25,000).

### 8.1 `round_idle_expiry` — one-player natural expiry (6,004 f, 10/10 checks)

Recipe: fresh boot → START 4 f press / 4 f release → 5 settle → **no input** until `$04C6`
is back at 1 → 60 more attract frames. Screenshots `start`, `pre_expiry` (first frame with
`$3087=$01`), `return` (the decision frame), `end`.

| Frame | Event |
|---|---|
| 0-7 | START press/release, `$04C6` 1→0 in 1 frame. While START is *held* the VBI re-runs the whole game init every frame (`INC $3001` `$09DD` → main loop `$0854`/`$0857` → `$085C` → `$0612` → fall-through INIT_SHARED `$0628`), so `$3000`/`$3087` read `$00` on 2 of the 4 held frames: the post-VBI sample lands between the `$3000-$30FF` clear (`$064C`) and the `$3087=$99` re-arm (`$076A`) — the same window the first-half `attract_timeout` check tolerates |
| 13 | first idle frame: `$3087=$99`, `$3088=$09`, `$3089=$00`, `$30A6/$30A8/$30A9/$30AE/$30AF` = `00/00/00/00/00`, best `$00×3`, scores `$00×6` |
| 64 + 60·k | `$3088` wrap → one BCD decrement of `$3087` **and** one `INC $3089` in the same frame (99 wraps, the last on the expiry frame) |
| **5943/5944** | **expiry / decision VBI**: `$3087` `$01→$00`, and in that one frame `$30A6` 0→1, `$30AE/$30AF` `$00/$00`→`$50/$00` (BCD 50 = 5+45×1), flags `$30A8/$30A9` `$01/$01`→`$00/$00` (zeroed at `$10B2-$10B4`, not re-set: score 0 < 50), `$04CC/$04CD` re-armed `$8F00`, `$04C6`→1 (attract) |
| decision+1 … +60 | attract: `$3087` stays `$00`, `$3088` frozen `$00`, timeout `$8F00`→`$8EC4` (−1/frame), `$26C6-$26DF` all-zero, rank row `ADMIRAL `, best/scores unchanged |

Findings:

- **`$3089` semantics — resolved** [V-live + V-stat]. `$1022 LDA $04C6 / BNE` gates the whole
  timer block on mode 0; `$3088` INCs every frame (`$1027`) and at `$3C` (`CMP #$3C`, `$102D`)
  is cleared while `$3087` BCD-decrements (`$1036-$103D`); **`$1041 INC $3089`** runs in the
  same pass. Measured: 99 increments over the 99 `$3088` wraps, +1 each, exactly on the wrap
  frames, value 99 at the decision *and* 99 sixty frames later (the round end does not clear
  it). A raw-byte scan of the whole `$0400-$3BFF` image finds **exactly one** reference to
  `$3089` — that INC (no STA/LDA/DEC/CPX/CPY; for comparison `$3087` has 7 refs, `$3088` 3).
  The only clear is the `$3000-$30FF` block clear inside INIT_SHARED (`$063D-$0650`,
  `STA $3000,Y` for Y=`$FF..0`), which runs at every game start (`$085C`→`$0612`→fall-through
  `$0628`) and at attract init. So `$3089` is a **write-only counter of seconds of play since
  the last INIT_SHARED** (mode-0 frames / 60), read by nothing — the HUD "TIME" prints `$3087`
  (`$0FE7`). The step-2 outliers are therefore just elapsed play-seconds: `$63` = 99 s at the
  first expiry, `$81` = 129 s at the second (§8.2 measures 99 and 129 again). Closes
  `docs/atari_states.md` §4 and §4-item-5 of this file.
- **Decision ordering** [V-live + V-stat]: one frame (5943/5944) carries the best-score copy, the
  `INC $30A6`, the threshold re-arm, the flag evaluation and the branch. Static order: best
  copy `$1056-$1086` (X=1 then X=0) → `INC $30A6` `$1089` → re-arm `$30AE=$05` then
  `+$45 × $30A6` `$108C-$10AE` → flags zeroed/set `$10B0-$10CC` → `ORA`/`BEQ` branch
  `$10D9-$10DF` → no-flag path `$1126 LDA #$01 / $1128 STA $04C6`.
- **No-bonus path** [V-live]: the message row `$26C6-$26DF` stays all-zero (the `$10E1-$1117`
  print never runs) and the attract timeout is re-armed to `$8F00` *before* the flag test
  (`$10CF-$10D6`), then counts down 1/frame (`$099D-$09AD`).
- **`$3087` stays `$00` in attract after a natural expiry** [V-live]: only INIT_SHARED re-arms
  it (`$076A`). Because START itself runs INIT_SHARED (§8.3) the next round starts at `$99`, so
  the "stuck timer" state is not reachable through real input.
- Best score `[0,0,0]` unchanged: score 0 is not greater than best 0, so the copy loop is a
  no-op [V-live].
- **Frame-number phase** [V-live]: recorded frame numbers move by 1 with the server's first
  boot (the `docs/atari_states.md` §0 quirk) — the expiry is frame **5944** when this scenario
  is the first boot on a server and **5943** when it runs later (both measured 2026-12-15,
  6,005 vs 6,004 recorded frames). The checks use windows, not exact frames, and cross-run
  comparisons must keep the same scenario order on a fresh server (§6).

### 8.2 `bonus_two_player_highscore` — bonus branch, second expiry, high score (7,855 f, 15/15)

Recipe: SELECT 4/20/4 → START 4/4 → 5 settle → **fire held on both ports** → run to the second
expiry + 25 frames → 20-frame settle → START again + 30 frames. Screenshots `start`,
`return`, `after_second_start`. Fire is held for 7,756 frames; 44 hits / 44 score events.

| Frame | Event |
|---|---|
| 0-27 | SELECT press/hold/release: `$04C7` 0→1, latency 3 frames, 0 extra toggles |
| 28-40 | START press/release (`$04C6`→0, latency 1) + 5 settle frames |
| 41 | fire held on ports 0 **and** 1 |
| 166 | first hit (P0): `$04C2` `$00→$03`; 16 of the 44 score events move a P1 byte (`$04C1/$04C3/$04C5`) |
| **5971** | **first expiry → bonus branch**: flags `$30A8/$30A9` `[1,1]→[1,0]` (P0 BCD 63 ≥ 50, P1 42 < 50), `$30A6` 0→1, threshold `$00/$00→$95/$00` = BCD 95 = (5+45×1)+45, row `$26C6` = `NEXT BONUS TIME AT 009500 ` (19-char string `$11F1` + 6 digits), `$3087=$30` (30 s re-arm), mode stays 0, best `$04C8-$04CA` `[0,0,0]→[0,99,0]`, timeout re-armed `$8F00` then zeroed again by the bonus branch (`$10E1-$10E3`) |
| **7771** | **second expiry → return**: P0 81 < 95 → flags `[1,0]→[0,0]`, `$30A6` 1→2, threshold re-armed `$95/$00` (5+45×2, **no** +45), `$3087=$00`, `$04C6`→1, best `[0,99,0]→[0,129,0]` |
| 7797-7816 | 20-frame settle in attract (screenshot `return`): scores persist `00/00/81/42/00/00`, title row `$2ED6-$2EDD` = `008100  `, `$3089=$81` (129), level 2, message row still printed |
| 7817-7854 | second START press/release + 30 frames (screenshot `after_second_start`): scores `00×6`, `$3087=$99`, `$30A6=0`, flags `$01/$01`, threshold `$00/$00`, message row cleared |

Findings:

- **Threshold ladder confirmed** [V-live + V-stat]: level 1 → re-arm BCD 50 then +45 → 95
  (`$95/$00`); level 2 → re-arm BCD 95 with no bonus (81 < 95) → return. The bonus test is the
  OR of the two player flags (`$10D9-$10DF`), so one qualifying player is enough.
- **Decision ordering inside one VBI** [V-live]: the best-score copy (`[0,0,0]→[0,99,0]`),
  `INC $30A6`, the threshold re-arm and the flag change are all sampled on the same frame
  (5971 / 7771); the static order is documented in §8.1. A post-VBI sample cannot separate
  them further — that needs breakpoints (out of step-3 scope).
- **Best score** [V-live]: `$04CA←$04C0+X`, `$04C9←$04C2+X`, `$04C8←$04C4+X`, X=1 then X=0,
  copy only when greater; the observed result equals the pairwise byte-wise max of the two
  players (`[0, 0x81, 0]` for P0 81 / P1 42). The title row prints `$04CA,$04C9,$04C8`
  (`$0FF5-$1006` + `$1358`) → `008100` at `$2ED6`.
- **Scores persist into attract** [V-live] and are cleared by the next START (`$0612`), which
  also re-arms `$3087=$99` and resets `$30A6`/flags/threshold via the INIT_SHARED block clear
  — i.e. the post-return START is a *full* restart, not just a score clear.
- **`$3095-$309C` latch, two-player** [V-live]: all **44/44** hit frames show exactly one
  shadow byte going `00 → non-zero` on the hit frame, and that index equals the **consumed
  shot slot** (the `$3023-$302A` life byte that drops to 0 in the same frame) in every case —
  slots 0-7, both players (consumed-slot histogram `0:4 1:6 2:11 3:7 4:2 5:3 6:8 7:3`,
  identical to the shadow-index histogram). Values seen over all 44 hits: `$01`×8, `$02`×18, `$03`×3, `$04`×15.
  The *source* of the non-zero read stays **[H]** (`docs/atari_states.md` §4); the observable
  contract (one-shot at `$3095+slot`, cleared next frame) now holds for the two-player path
  too, which the step-2 one-player run could not show.
- **Rank row** [V-live]: `$2EB8-$2EBF` decodes `ADMIRAL ` on every recorded frame of the round
  (`$04CE=0`); no re-point during play.
- **Message row lifecycle** [V-live]: written at the bonus decision (5971), still present
  1,800 frames later at the return (7771) and 20 frames into attract, and cleared only by the
  next INIT_SHARED (`$26BE-$26E5` zeroing, `$0672-$067A`) — the row after the second START
  decodes to spaces.

### 8.3 `start_during_play` — a second START restarts the round (232 f, 4/4)

Recipe: START → 5 settle → fire held 175 frames → START pressed again for 4 frames (fire still
held) → 40 frames. Checks:

- `$04C6` stays `$00` over all 219 recorded frames — a second START never returns to attract
  (the VBI writes `$04C6=0` whenever START is read low, `$09D6-$09E2`).
- **The round restarts**: `$3087` `$96 → $99` at frame 189, the frame after the held START.
  Path: VBI `INC $3001` + `$04C6=0` (`$09DD-$09E2`) → main loop `$0854 LDA $3001 / BNE` →
  `$085C` (`$022F`, `$D40F`, `$04C6`) → `$0612` (clears `$04C0-$04C5`, `$3000`) → **falls
  through into INIT_SHARED `$0628`** (block clear `$3000-$30FF`, `$3087=$99` at `$076A`,
  `$30A8/$30A9=$01/$01` at `$066A-$066F`, `$308D=$60`/`$308E=$A0`). The gun state goes with
  it: reload lock `$303F=0`, ammo `$3041=$02`, and (fire still held) the new magazine spawns
  again 30 frames later (slot life `$3023-$302A` = `00 00 9E 76 00 00 00 00`).
- Consequence recorded in §8.1: because `$3001` is only zeroed *inside* INIT_SHARED (`$077E`)
  and the VBI re-increments it every held frame, **holding START re-runs the whole init every
  frame** — visible as `$3000`/`$3087` reading `$00` on 2 of the 4 held frames.
## 9. Second-half lead verification (2026-12-15)

`s1-trace-b`'s report checked against the files and a live partial re-run by the lead:
- `tools/atari_trace.py` now has 11 scenarios (8 first half + `round_idle_expiry`,
  `bonus_two_player_highscore`, `start_during_play`); the three new JSONs parse, their
  `checks_passed` read 10/10, 15/15 and 4/4 and all 9 new PNG sha256s match the PNGs on
  disk. `round_idle_expiry` measured `$3088` wraps = 99 = `$3089` increments, `$3089`=99 at
  the decision; `bonus_two_player_highscore` decisions at 5971 (bonus, threshold 95, message
  `NEXT BONUS TIME AT 009500 `, timer `$30`) and 7771 (return, best 129, title row
  `008100  `); `start_during_play` restarts the round at frame 189 with `$04C6` never 1.
- Lead re-ran `--scenario start_during_play` alone on a fresh server: 4/4 checks, exit 0
  (9 s wall, 232 frames, 67 KB). The two long scenarios were not re-run by the lead; their
  determinism (0-field diff, 27/27 PNG sha256 across two full fresh-server runs, 83/83
  checks) is the subagent's measured claim.
- The subagent's full `--scenario all` run took ~18-19 min (1093 s / 1132 s) on the shared
  local model host; a full trace re-run is now the most expensive regression, so keep
  smoke tests to the scenario being changed and run `all` only at a step gate.

## 10. Ledger of later closures (2026-12-15/16, step 4 models)

- The title rank re-point writer (open in §4/§5 for the first half): closed statically in
  `docs/atari_models.md` "Round, mode and timer flow" - the rank row is written by
  `$1009-$1021` every full VBI; the recorded frame-85 change in `title_option` is the first
  full VBI after the SELECT/OPTION release-wait (hold VBIs exit via `$09E8` and keep the row
  stale). No delayed writer exists.
- `$3089` single-writer behaviour confirmed across 22k frames (flow validator, 0 mismatches).
- Timer wrap phase: "first-increment frame + 60k" (recipe-dependent), not a fixed 64+60k.
  Note: a superseded `$3089` question remains only in the older docs' wording; the model
  section in `docs/atari_models.md` is authoritative.
