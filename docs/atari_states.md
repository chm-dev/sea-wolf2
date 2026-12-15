# Seawolf II — deterministic state captures (Stage 1 step 2, first half)

Runner: [`tools/atari_states.py`](../tools/atari_states.py) · manifest:
[`tests/data/atari_states.json`](../tests/data/atari_states.json) · screenshots:
`shots/recon/atari_*.png` (sha256 in the manifest) · produced 2026-12-15 by subagent
`s1-states-a`. Every scenario starts from a fresh boot (NTSC config, `fresh()`,
`boot(XEX)`, 320-frame wait) and uses **real input only** — no pokes, no forced state.
Reproduce: `python tools/atari_states.py [--scenario all|name[,name]] [--token PATH]
[--no-quit]`. Exit 0 iff every check passed. `tools/atari_live.py` was **not** modified.

Claim tags: **[V-live]** measured from live emulator output on 2026-12-15 ·
**[V-stat]** from the reachable disassembly (`docs/atari_disasm_0400.txt`) ·
**[H]** hypothesis, needs a trace.

## 0. Boot, latency and measurement constants

| Item | Value | Tag |
|---|---|---|
| Boot wait | 320 frames after `boot()`; ready-verified each run: `$04C6=1`, `$3000=1`, VVBLKD `$0224=$0965`, `$3087=$99`, `$3088=$00` | [V-live] (anchor-proven, re-verified) |
| Attract timeout at the read | `$04CC/$04CD` = `$E0/$8D` or `$DF/$8D` (≈288/289 frames since `INIT_ATTRACT`, init `$8F00`) | [V-live] |
| First-boot-per-server quirk | the **first** boot after an AltirraBridgeServer start lands 1 frame later vs `INIT_ATTRACT` than later boots on the same server (289 vs 288; observed on servers of runs 1/2, A/B and the det probe). Title-attract PNG phase differs by that 1 frame; all state values and later scenarios are unaffected. Verification runs therefore start each run on a **fresh server** | [V-live] |
| Console key press→effect latency | SELECT/OPTION toggle: 2 frames (probe) / 3 frames (runs); START→`$04C6=0`: 1 frame (VBI marks `$3001`, foreground consumes). Runner holds 4 frames, polls each frame, records the measured latency and fails if > hold | [V-live] |
| Long hold | 0 extra toggles while the key is held 20+ frames (release-wait loop `$0824-$082E` / `$0845-$084F`) | [V-live]+[V-stat] |
| Joystick press→X change latency | 1 frame; step 1 unit/frame; STICK bit 2 = left (X−), bit 3 = right (X+), active-low; centred `$0278`=`$0F` | [V-live] |
| Player X | **`$308D`** (player 0, init `$60`=96) / **`$308E`** (player 1, init `$A0`=160); clamps: min **`$37`=55**, max **`$C8`=200**; left clamp reached in 41 steps, right in 145 | [V-live]+[V-stat `$0E06-$0E3E`] |
| **Correction to the task brief** | "player X (`$302F`)" is wrong: `$302F-$3032` are shot slots 4-7 X (player 1's shots; written only by the fire code `$0E91` and cleared at init `$06AE`/`$1164-$116D`). They stayed `$00` throughout the move test while `$308D` moved to both clamps | [V-live]+[V-stat] |
| Boat X `$303B-$303E` | image `$40/$48/$C0/$C8`; drift **once per 256 frames**: `INC $303B/$303C`, `DEC $303D/$303E` (`$11C4-$11CD`, gated on `$14 & $FF == 0`); observed events at window frames 231 and 487 | [V-live]+[V-stat] |
| Headless throughput | ≈2,800 emulated frames/s (1000-frame gate = 0.36 s); machine is **gated, not free-running**, between bridge commands (1.0 s python sleep changed nothing) | [V-live] |

## 1. Scenarios (recipe → evidence)

`input_timeline` in the manifest lists each segment as `{frames, joy, fire, consol, action}`;
`press`/`hold`/`release` describe the transition vs the previous segment (format notes in
the manifest meta).

| # | Scenario | Recipe (after the 320f boot wait) | Key live values | Screenshot |
|---|---|---|---|---|
| 1 | `title_attract` | no input | `$04C6=1`; `$3087=$99 $3088=$00 $3089=$00`; timeout `$E0/$8D`; best `$04C8-$04CA=$00×3`; **the boot screen is the high-score/rank page**: "LEVEL: ADMIRAL" + "HIGH SCORE: 000000" + SEAWOLF II / (C)(P) 1983 EPYX / (C)(P) 1983 BALLY/MIDWAY + SCORE/TIME 99/SCORE HUD (confirmed visually, sha in manifest) | `atari_title_attract.png` |
| 2 | `title_select_player1` | SELECT press 4f / hold-check 20f / release 4f | `$04C7 $00→$01`, latency 3f, 0 extra toggles | `atari_title_select_player1.png` |
| 3 | `title_option_ensign` | OPTION press 4f / hold 20f / release 4f | `$04CE $00→$01`, latency 3f; **title visibly differs**: rank line reads "LEVEL: ENSIGN" in the shot (see §2.3) | `atari_title_option_ensign.png` |
| 4 | `title_option1_player1` | SELECT 4/20/4 then OPTION 4/20/4 | `$04C7=1 && $04CE=1` | `atari_title_option1_player1.png` |
| 5 | `play_idle` | START 4f/rel 4f, then 120f idle | `$04C6=0` latency 1f; timer ticks: `$3087=$97 $3088=$04 $3089=$02`; timeout `$00/$00` (zeroed at game start); scores `$00×6` | `atari_play_idle.png` |
| 6 | `play_player1` | SELECT 4/20/4, START 4/rel | `$04C7=1`, `$04C6=0` | `atari_play_player1.png` |
| 7 | `play_option1_player1` | OPTION 4/20/4, SELECT 4/20/4, START | `$04CE=1 $04C7=1 $04C6=0` | `atari_play_option1_player1.png` |
| 8 | `play_move_edges` | START, hold left→clamp, hold right→clamp, centre + 600f boat window | left: 96→55 (`$37`) in 41 steps, clamp stable; right: 55→200 (`$C8`) in 145 steps; `$308E` and `$302F-$3032` unchanged; boat drift 2 events/600f | `atari_play_left_edge.png`, `atari_play_right_edge.png` |
| 9 | `play_fire_reload` | START, hold fire (port 0) ~310f, release, wait clear, re-press | see §2.2 | `atari_play_reload_lock.png` |
| 10 | `timer_end_return` | START, idle (no input) to natural expiry | see §2.4 | `atari_timer_end.png`, `atari_timer_return.png` |

## 2. Mechanics verified live

### 2.1 Joystick / player ownership
With `$04C7=0` only STICK0/port 0 moves `$308D`; with `$04C7=1` the movement loop scans
Y=1 (STICK1→`$308E`) then Y=0 (STICK0→`$308D`), and the fire loop scans triggers X=1 then
X=0 `[V-stat $0E02-$0E06, $0E48-$0EAB]`. All scenarios here use port 0.

### 2.2 Fire / reload (`play_fire_reload`)
Baseline `$3041=$3043=$303F=$00`, slots clear. Holding fire (frames from press):
shots spawn at **1, 34, 67, 100** (interval 33 = cooldown `$20` + 1 check frame);
`$3041` sequence `$03,$02,$01,$00` (DEC, `& $3`); on the wrap `$303F=$98` (152) is set the
**same frame** as the 4th shot; slot order 3,2,1,0 (slot = `$04C7*4 + ammo`; the `$1F8F`
lookup table is the identity `[V-live memdump, V-stat $0E82-$0E96]`); shot X = player X
(`$60` here); slot life starts `$AC`, decays ×2/frame with a `$14`-parity +1 wobble and the
slot clears below `$40` (≈66-70 frames alive) `[V-live timeline in manifest]`.
While the lock is active the HUD shows a **"RELOAD"** label — this corrects PORTING_PLAN
§2.3's remark that the `$1233` string has no code reference (display path untraced `[H]`).
With fire **still held** the game auto-starts a new magazine at frame 285 (lock release ≈
lock frame + `$20` + `$98`); after release the cooldown+lock were clear 7 frames later and
a re-press fired 1 frame later (slot life `$AA`) `[V-live]`.

### 2.3 Title screen identity and the OPTION effect
- The boot/title screen **is** the high-score/rank page (scenario 1, visual confirmation).
- OPTION press toggles `$04CE` 0→1 **and the title visibly changes**: the rank line reads
  "LEVEL: ENSIGN" (manifest shot `atari_title_option_ensign.png`, taken ~28 frames after
  the press). Mechanism: the title message/bonus pointers `$CA-$CD` are chosen by `$04CE`
  (`$0B62-$0B88`) and re-pointed by the `$307B` scroll-phase event `[V-stat]; the live
  switch by frame ~348 is [V-live]; the exact re-point frame is [H]`.
- Frame-aligned isolation experiment (4 boots, one server, shot at absolute frame 320):
  no-input `bda3b8b6…`, OPTION@100 `9f2a6545…` (`$04CE=1`), SELECT@100 `c554499f…`
  (`$04C7=1`), plus the first-boot variant `7efb83f2…`. OPTION vs SELECT (identical input
  timing) differ **in the rank line** ⇒ the `$04CE` flag itself changes the title
  [V-live]. SELECT vs no-input differ **only in the attract demo-animation phase** ⇒ mere
  console-input timing perturbs the presentation (hypothesis [H]: the foreground
  release-wait loop delays the `$30B0/$30B1` double-buffer copies / scroll-phase
  consumption). Consequently a plain PNG-hash diff of two title scenarios cannot isolate
  OPTION; the manifest records both hashes and the docs record this experiment.

### 2.4 Mission timer and expiry (`timer_end_return`)
`$3087` (BCD `$99`) frozen in attract; ticks only in gameplay (`$1022` gate on `$04C6`),
`$3088` 0-59 divider, `$3089` = elapsed-seconds counter (INC `$1041` on the same 60-frame
tick; read `$02` after ~2 s) `[V-live]`. Natural expiry with no input: `$3087` first reads
`$00` at frame **5931** after START and `$04C6` returns to **1** in the same frame;
total input-phase frames 5954; scores `$00×6`; best `$04C8-$04CA` unchanged (`$00×3`);
at expiry the bonus threshold is **re-armed** (`$30AE/$30AF $00/$00 → $50/$00` = BCD
5+45×`$30A6`; `$30A6` 0→1) and the attract timeout is re-armed `$8F00`
(`$108C-$10D6`, `[V-stat]`) — the bonus branch was NOT taken (mode went to attract, no
"NEXT BONUS TIME" message) `[V-live]`. Cap of 7500 frames was not approached; nothing was
poked.

## 3. Determinism

Two full runs (`run A`, `run B`), each on a **fresh server** (first-boot phase), final
tool: manifest difference = **0 fields** (except `meta.generated_utc`); all 12 screenshot
sha256 identical; on-disk PNGs match the manifest. A third clean-server run (earlier tool
revision, identical values/sha except the check-name edit between revisions) agrees.
Earlier contaminated runs (server reused after probes) showed only the §0 first-boot-phase
title PNG difference; all state values matched.

## 4. Unknowns / for the next task (hit/explosion/bonus/rank captures)

- [H] mechanism of the console-input timing shift of the attract animation (§2.3).
- [H] exact scroll-phase frame at which the title rank line re-points to the `$04CE` page.
- [H] display path of the HUD "RELOAD" label and of the rank/score text rows
  (`$1233` string, `$05BC/$0FE7` timer display) — trace needed.
- Scoring/hits/explosions/bonus/rank states need real shot-on-target play (POKEY RANDOM
  spawn phase) — out of scope here (no scoring in this task); the Runner's
  `seg/press_consol/joy_hold_until_stable/shot/check/state` helpers and the `@scenario`
  registry are the extension points.
- Two-player port-1 movement (`$308E` via STICK1 when `$04C7=1`) is mapped [V-stat] but
  not yet captured as a scenario.
- `$30A6` (level counter) semantics beyond "INC at round end" are [H].