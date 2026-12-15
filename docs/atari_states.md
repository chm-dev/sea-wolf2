# Seawolf II — deterministic state captures (Stage 1 step 2)

Runner: [`tools/atari_states.py`](../tools/atari_states.py) · manifest:
[`tests/data/atari_states.json`](../tests/data/atari_states.json) · screenshots:
`shots/recon/atari_*.png` (sha256 in the manifest) · produced 2026-12-15 by subagent
`s1-states-a` (scenarios 1-10, sections 0-4) and `s1-states-b` (scenarios 11-14,
sections 5-9). Every scenario starts from a fresh boot (NTSC config, `fresh()`,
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
| 11 | `play_hits_score` | START, hold fire (port 0) to 780f | see §5 | `atari_play_hits_score.png`, `atari_play_hits_score_explosion.png`, `atari_play_hits_score_explosion_late.png` |
| 12 | `bonus_rank_message` | SELECT, START, hold fire on **both** ports to natural expiry and the return | see §6 | `atari_bonus_rank_message.png` |
| 13 | `play_high_score` | SELECT, START, hold fire both ports through expiry rounds until return | see §7 | `atari_play_high_score.png` |
| 14 | `play_rank_ensign` | OPTION, START, 60f play | see §8 | `atari_play_rank_ensign.png` |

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
(correction 2026-12-15, `docs/atari_models.md` RNG/spawn §2: attract DOES spawn and move
demo targets through the same spawn system; only the timer is gated on `$04C6`),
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

## 4. Unknowns / open questions (updated after the second half)

- [H] mechanism of the console-input timing shift of the attract animation (§2.3).
- [H] exact scroll-phase frame at which the title rank line re-points to the `$04CE` page.
- [H] display path of the HUD "RELOAD" label and of the rank/score text rows
  (`$1233` string, `$05BC/$0FE7` timer display) — partially resolved in §5-§8 (score and
  bonus rows traced), RELOAD label write site still untraced.
- [H] **source of the non-zero collision-scan shadow bytes** `$3095-$309C` on hit frames
  (§5.4): the VBI shadow copy at `$09B8` reads GTIA `$D000-$D007`; on Altirra the read
  returns `$00` in normal frames even though `$0994` writes boat X (`$40/$48/$C0/$C8`) and
  DLI band 4 (`$1462-$147A`) writes `$302F-$3032` into `$D000-$D003` every frame. On hit
  frames one byte (`$3095 + consumed-shot-slot`) reads a small non-zero value for exactly
  one frame. CPU-write watchpoints on `$D000/$D003` did not catch a writer (only the
  known band-4/boat-copy writes); the value has no slot+1 pattern (slot 0 observed with
  both `$01` and `$04`). Static writers of `$D000-$D003` are only `$0994`, `$1465-$147A`
  and the round-end clear `$1170-$1179`. Unresolved -> port-phase question.
- [H] why `0B` never persists: the despawn (`$136D`) clears active/type/phase in the same
  VBI that would increment to `0B` (§5.5); a frame where `0B` is visible was never observed.
- [H] score-display scale: the middle byte `$04C2/$04C3` changes by the hit value and the
  HUD prints `[C0][C2][C4]` (§5.2), so one value-3 hit shows "000300" — the ×100 meaning
  of the middle pair is display convention, not traced to a multiply.
- `$3089` semantics: NOT a simple elapsed-seconds counter — it read `$63` right after the
  first expiry re-arm and `$81` at the attract return (§6); counter direction/source needs
  a trace. (First-half §2.4 called it "elapsed-seconds"; corrected here.)
- Two-player port-1 movement (`$308E` via STICK1 when `$04C7=1`) is mapped [V-stat]; the
  second-half scenarios keep both sticks centred (rows-only hit geometry makes movement
  irrelevant for scoring — §5.3).
- `$30A6` (level counter) semantics: now pinned as "bonus-decision counter", INC once per
  expiry VBI, drives the threshold re-arm `5+45×$30A6` (§6) [V-live+V-stat].

## 5. Hits, score and explosions (`play_hits_score`, scenario 11)

Recipe: START, then fire held on port 0, joystick centred; 780-frame capture window with
per-frame polling of `$04C0-$04C5`, `$3045-$3062`, `$3095-$309C`, `$3023-$3032`, `$3085`.

### 5.1 Hit timeline
Observed score-change frames: **159 and 337** on the probe server (four independent boots,
identical — POKEY RNG is deterministic per `fresh()` boot), **214** (single hit) on a later
boot with the scenario's exact 5-frame-later fire start. Hit cadence/phase is therefore
recipe-sensitive but deterministic per recipe; the manifest records the exact frames and the
two-run comparison asserts they repeat.

### 5.2 Score add is a BCD add against the type table
Hit value table `$11D5-$11DC` = `00 01 01 03 03 05 05 10` (`$11DD=$10`), indexed by the
target **type byte `$3048+slot` before the hit** [V-stat image + V-live: types `03` and
`04` both add BCD `03`]. The add goes to the player's middle byte `$04C2` (P1: `$04C3`)
with carry to `$04C0`: observed `$04C2 $00→$03→$06` across two type-`04` hits [V-live].
HUD prints `[C0][C2][C4]` left-to-right (score "000300" after one value-3 hit —
`atari_play_hits_score.png`) [V-live]; the ×100 scale of the middle pair is [H] (§4).

### 5.3 Hit geometry: row bands, not columns
The collision scan (`$0CC7-$0D76`) buckets the shot's row byte `$3013+slot` (+4) through
the `$1F5A` table (`40 50 60 70 80 90 A0`); bucket `Y<3` selects **target slot Y**; the
X position of the shot plays no part. Live proof: the explosion (starburst, drawn at the
shot X via `$0CF6/$305A+`) appears in the boat's column while the hit target (orange sub)
sat far right in the same frame (`atari_play_hits_score.png`, probe shot at f159). Shots
rise: row byte `$3013+slot` decrements 1/frame from `$AA`.

### 5.4 Hit-frame marks and the collision shadow
On the hit frame [V-live]: type `$3048+slot → $08`; direction `$3051+slot → $00`; timer
`$3057+slot` set to 8 then DEC'd to `$07` in the same VBI; explosion-sound counter
`$3085 = $20`; the shot of the matching slot is consumed (`$3023/$302B+slot → $00`).
The shadow byte `$3095 + consumed-slot` flips `00 → non-zero` in that frame and back to
`$00` in the next VBI (one-shot). The non-zero value has no slot pattern ($01, $04, $04
observed for slots 0, 3, 0) and its source is unresolved [H] — see §4; the game's scan
consumes exactly the slot whose shadow byte it found non-zero, so the observable contract
(one-shot latch at `$3095+slot`, one frame) is what the checks assert.

### 5.5 Explosion progression
`$3048+slot` advances `08 → 09 → 0A` via INC every 8 frames (`$0DC6+`), then the target
despawns (`$136D`: active/type/phase → 0). Observed offsets from the hit frame: `09` at
+7, `0A` at +15, despawn at +23 (both probe hits and the scenario hit) [V-live]. `0B` is
transient within the same VBI and never observed persisting [V-live+H]. The explosion
record bytes `$305A-$307F` (Y=3-5 offsets, used by the explosion blit path) were never
written in any captured window — the visible starburst is the target-cell glyph swap
(`$12E3`), not those records [V-live absence].
Visual series (visual inspection, 336×224 captures): the orange starburst **is visible at
states `08` and `09`** (hit-frame shot `atari_play_hits_score.png` and
`atari_play_hits_score_explosion.png`); the state-`0A` capture
(`atari_play_hits_score_explosion_late.png`) shows **no discernible explosion glyph** at
this resolution — what `0A` draws instead is [H] (possibly an off-screen or dim variant of
`$12E3`'s glyph list `00 4F 50 00 00 A0 51 52 00 00`).

## 6. Round-end bonus / rank decision (`bonus_rank_message`, scenario 12)

### 6.1 Recipe and reachability
The first natural expiry (~5940 frames after game start) re-evaluates the bonus flags
**only at that moment** (`$1022+` timer-expiry path; not per-frame — this corrects the
lead's brief). One-player fire-held reaches **BCD 49** at the first expiry vs threshold
**BCD 50** — misses by 1 and returns (probe, 14 hits, 420→5940 frames). The **two-player
recipe** (SELECT on title → `$04C7=1`, then fire held on **both** ports) roughly doubles
the hit rate (44 hits observed) and **does** qualify: probe expiry score P0 `54` / P1 `58`
≥ 50 → bonus branch taken; the scenario runs qualify with P0 63-81 / P1 42-75 depending
on boot phase [V-live].

### 6.2 Decision-frame semantics
At the expiry VBI, in order: best-score copy (§7); `INC $30A6`; threshold re-arm
`$30AE/$30AF = BCD(5 + 45×$30A6)`; flags `$30A8/$30A9` zeroed then set when that player's
score qualifies (`$04C0+X vs $30AF` then `$04C2+X vs $30AE`, unsigned byte compare);
if either flag set → **bonus branch**: threshold += BCD `$45`, message row `$11F1`
("NEXT BONUS TIME AT ") + threshold digits printed to `$26C6+`, `$3087 = $30` (30 s
re-arm), mode stays 0; else → return: mode 1, scores/best persist (§7.3) [V-stat
`$108C-$1124` + V-live].
Live values: `$30AE/$30AF` init **`00/00`** and are written only inside the expiry VBI
(lead's "initial 00/00" confirmed; prev-frame read `00/00`). First expiry (level 0→1):
threshold `00/00 → 50/00` (BCD 5+45×1); bonus adds +45 → **`95/00`**; message row decodes
to **"NEXT BONUS TIME AT 009500"** and is visible on screen in
`atari_bonus_rank_message.png`; `$3087=$30` after. Second expiry (level 1→2, +1800f):
threshold re-arms to the same `95/00` (5+45×2); score P0 75/81 < 95 → flags 0 → **return**
(mode 1) [V-live]. The checks recompute the flags from score-vs-rearmed-threshold and the
mode from the flags, so the scenario passes on either branch and records which one fired.

### 6.3 Rank row
During play `$2EB8-$2EBF` holds the rank render every VBI (`$1009-$1021`, table `$1204`
"ADMIRAL ENSIGN  !!!!", screen code = chr−`$20`): default (`$04CE=0`) decodes to
`"ADMIRAL "` — verified live in scenario 12 [V-live+V-stat].

## 7. Best score and the high-score screen (`play_high_score`, scenario 13)

### 7.1 Best-score copy
At the expiry VBI, X=1 then X=0: if `$04C0+X > $04CA` etc. the triple is copied —
`$04CA ← $04C0+X`, `$04C9 ← $04C2+X`, `$04C8 ← $04C4+X` [V-stat `$1056-$1083`]. Live:
score P0 54 / P1 58 → best `00/58/00`; score P0 66 / P1 75 → best `00/75/00`; scenario
P0 81 / P1 66 → best `00/81/00`. Observed behaviour equals **pairwise byte-wise max** of
the two players' triples in all samples; whole-triple-copy-on-greater is the static reading
and is indistinguishable from byte-wise max in these samples [V-live vs V-stat].
The lead's guess "best for 12 pts = `$04C8=12`" is wrong: the middle byte lands in
**`$04C9`** (`$04C8` takes `$04C4`); display order is `$04CA,$04C9,$04C8` left-to-right
(`$0FF5-$1006` via `$1358`).

### 7.2 Title HIGH SCORE row
After the return the title page shows the best as six digits in `$2ED6+` (print order
CA, C9, C8): best `00/75/00` → "007500", scenario best `00/81/00` → "008100" — decoded
from the PNG and from the `$2ED6` row codes; `atari_play_high_score.png` /
`atari_title_after.png` (probe) show "HIGH SCORE: 007500" [V-live].

### 7.3 Scores persist into attract — correction
The return does **not** clear `$04C0-$04C5`: 10 frames after the return the scores still
read `66/75` (probe) and `81/66` (scenario); the attract HUD keeps printing them
("006600" / "007500" visible in `p2_title_after` probe shot). They are cleared at the next
game START via the `$0612` init [V-live]. The first half's `timer_end_return` check
`scores_zero_after_return` passed **vacuously** (that idle round never scored); treated as
a correction, not a contradiction (§9).

## 8. ENSIGN rank row (`play_rank_ensign`, scenario 14)

OPTION on title (`$04CE=1`) then START: `$2EB8-$2EBF = [25 2E 33 29 27 2E 00 00]` →
decodes to **"ENSIGN  "** (trailing spaces), distinct from the ADMIRAL render; `$04CE=1`
and `$04C6=0` during play [V-live]; render derived from `$1009-$1021` + table `$1204`
[X=`$04CE*8+7` down, Y=7..0, SBC `$20`] [V-stat]. Screenshot `atari_play_rank_ensign.png`.
**The rank row is not drawn anywhere on the gameplay screen** (visual inspection: the
capture shows no rank line; `$2EB8` is screen RAM written every VBI but unmapped to a
visible display list line during play) — the byte evidence is the capture; the visible
rank line exists on the title page only (§2.3, `atari_title_option_ensign.png`).

## 9. Corrections to previously reported facts (second half)

1. `$30A8/$30A9` are **not** re-evaluated per frame; they are set once at init
   (`$066A-$066F` = `01/01`) and re-evaluated **only at the timer-expiry VBI** (§6.2).
2. `$30AE/$30AF` init `00/00` (lead's brief) and are written only inside the expiry VBI
   (re-arm `5+45×$30A6`, +`$45` in the bonus branch) — first-half §2.4's "rearmed at
   expiry" reading stands; the "initial" value is `00/00`, not the re-arm value.
3. Best-score mirror is `$04CA←$04C0`, `$04C9←$04C2`, `$04C8←$04C4` (per player, X=1
   first); the lead's "`$04C8=12` for 12 pts" guess points at the wrong byte.
4. Scores do **not** zero on the attract return (§7.3); the first-half check was vacuous.
5. `$3095-$309C` are a VBI shadow copy of `$D000-$D007`, not dedicated collision latches;
   the hit-frame non-zero values have no slot+1 pattern (§4, §5.4).
6. Explosion record bytes live at `$305D-$305F/$3065-$3067/$306D-$306F/$3075-$3077`
   (Y=3-5); the lead's wider ranges are supersets; none were written in captured windows.
7. `$304B-$304D` ("delay") toggle `00/01` every frame after spawn — a parity/animation
   byte, not a counted delay.
8. `$3089` is not a plain elapsed-seconds counter (§4).
9. Hit detection is row-band based (X-irrelevant) — §5.3; the shot-shadow one-shot latch
   (§5.4) gates which shots the scan even considers.

## 10. Second-half determinism

Two full-manifest runs (all 14 scenarios), each on a **fresh** AltirraBridgeServer
(ports 6505 and 6506), final tool revision: deep field-by-field manifest diff ignoring
`meta.generated_utc` = **0 fields**; all **18** screenshot sha256 identical between runs
and matching the on-disk PNGs; **69/69** checks passed in both runs (14/14 scenarios).
Hit and decision frames repeat exactly across server instances (hit at +214; bonus and
return decisions at +5931/+7731 after START+5 in both runs), confirming the POKEY-RNG
determinism per `fresh()` boot also holds across servers. An earlier same-code pair of
runs (ports 6503/6504, before a descriptive-clause fix in the `screenshots_recorded`
check detail and the explosion-shot rename) was likewise 69/69 and mutually consistent
apart from that clause; the final pair regenerates the manifest with the corrected text.