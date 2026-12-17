# Stage 4 — playable core (input, logic, collision, scoring, timer, rendering bridge)

Status: **complete 2026-12-16** (working tree, uncommitted). The ROM boots to attract, START
enters a playable round: boats move, shots fire with the original cadence/magazine/reload rules,
targets spawn per the validated spawn model, hits mark/explode targets and add BCD score, the
round timer counts down and expiry returns to attract (or re-arms the bonus clock). Built and
tested in MesenCE-MCP; **not play-tested by a human yet** — checklist in §7.

Deliverables: `src/game_logic.h`, `src/game.c`, `src/game_state.c`, `src/objects.c`, `src/rng.c`
(shared, platform-neutral), `src/nes/nes_input.c`, `src/nes/nes_display.c` (object layer),
`tools/gen_nes_sprites.py` + `src/nes/gfx_sprites.{c,h}` (generated), `tools/host_parity.c` +
`tools/port_parity.py` + `tests/host_gameplay.ps1` (host parity), `tests/nes_gameplay.mjs`
(Mesen), and this document.

## 1. Architecture

### 1.1 State layout (D3: Atari coordinates/timing stay the logic language)

The whole modelled Atari state is mirrored byte-for-byte in two flat arrays (`src/game_logic.h`):

| array | mirrors | size |
|---|---|---|
| `sw_st[]` | `$3000-$30B2` | 179 B |
| `sw_os[]` | `$04C0-$04CF` | 16 B |

Offsets are named (`ST_T_OCC`, `OS_SCORE`, …) and match the models' address maths, so a state
diff against a golden trace is a plain byte compare. Display-only state that has no Atari
counterpart lives beside it (`src/nes/nes_display.c` `po_*` trackers, ~40 B, and
`src/nes/nes_hud.c` shadows; the play object pass itself is bank-1 code in
`src/nes/gfx_display_playobj.c`). RAM cost of the port: `_DATA`+`_BSS` end at `$061A`,
**486 B free** of 2048 (build.ps1 prints it; the §11 rewrite added the play object state).

### 1.2 Frame structure (the deferred-VBI equivalent)

`src/main.c` keeps the Stage-2 loop: `vsync(); game_frame(); platform_frame();` — one update per
displayed frame (D7, 60 Hz), everything in C, **nothing in the NMI** (GBDK's NMI stays the OAM
DMA; per AGENTS the ISRs stay short). `game_frame()` (`src/game.c`) runs, in the Atari's
deferred-VBI order (models 4b §9 / 4c §4 / 4d §2):

1. attract-timeout countdown `$04CC/$04CD` (every frame, incl. early-exit frames);
2. START edge → `gs_init_game()` + RNG reseed, **no simulation this frame** (the original's VBI
   early-exit + same-frame foreground INIT);
3. SELECT / OPTION edges → `$04C7` / `$04CE` toggles;
4. attract-timeout window check (hi byte `$01-$7F` → re-init attract);
5. `ob_banner_tick` (`$30A5`) → shadow copy `$3013←$3023` → `ob_move` (slots 2→0) →
   `ob_presentation` (cadence gate, `$307A/$307B`, `$30B0/$30B1`) → `ob_spawn` (S1-S4 RNG
   sites, one spawn per frame) → `ob_collision_scan` → `ob_records_blit` (×2 passes) →
   `ob_explosion_timers` → `ob_players_move` → `ob_fire` → `ob_decay` (level+1 passes) →
   `ob_sfx_tick` (odd-parity frames) → `ob_boat_drift` (every 256) → `ob_sound_presence`
   (4e ch3/ch4 state flags);
6. mode 0: timer block (`$3087/$3088/$3089`) then round-end evaluation; mode 1: SFX counters
   cleared and the title-music step (`$30B2`, once per 3 frames);
7. results phase (`$30A6` ≠ 0 → clear unqualified players' shot X).

`platform_frame()` → `game_render()` (`src/nes/nes_display.c`): scene switch by `$04C6`
(1 = title, 0 = play) and the object layer (§1.4).

### 1.3 Ported models → C

| C | model | notes |
|---|---|---|
| `src/rng.c` | `rng_model.UniformSource` | xorshift32 masked to 32 bits; seed `0x5EED`, reseeded per round (G3: call-site odds preserved, not POKEY phase) |
| `ob_spawn/ob_move/ob_presentation/ob_explosion_timers` | `spawn_model.SpawnModel` | slot order 2→1→0 / 2→0, residual clear sets, type-7 banner + sign bit |
| `ob_fire/ob_decay/ob_sfx_tick/ob_collision_scan` | `collision_model.CollisionModel` | 33-frame cadence via `$20` cooldown, `(ammo-1)&3` slot, `$98` reload lock, decay wobble bands `$90/$68/$40`, `$14` parity |
| `gs_*` (init chain, timer, round end, results) | `flow_model.FlowModel` | BCD add/dec with the 6502 truth tables, best-score copy X=1→X=0, threshold ladder `BCD(5+45·n)`, qualification flags, bonus branch vs attract return |
| `ob_players_move`, `ob_boat_drift` | `movement_model` §7 | 1 unit/frame, clamps: left stops at `$37` (model gate `px >= $38`), right at `$C8`; drift every 256 frames |

`ob_collision_scan` first copies **all eight** latch bytes (the Atari samples GTIA in one raster
pass; a later slot must not see an earlier slot's hit mutation), then runs the 4b scan.

### 1.4 Collision latch: software contract (the one deliberate geometry decision)

`$3095-$309C` on the Atari is a copy of the GTIA collision registers — hardware latches fed by
missile/player-vs-playfield **pixel** overlap. Reproducing that needs the playfield bitmap per
column; the goldens show it is not reducible to row bands (latch=8 frames with no record, records
consuming shots at life values that do not line up with any band rule). Per the Stage 4 brief the
port computes the same *observable contract* with the 4b row-band geometry:

* hit path: band 0-2 with a live target (`type < $08`) → latch bit0 → the 4b hit bookkeeping
  (target `type→8`, `dir→0`, `timer→8`, BCD score add, shot consumed, `$3085=$20`); consumption
  makes the latch one-shot per shot;
* record path: **not latched in Stage 4** — the record arrays (`$306A/$3072`), the blit/end-of-life
  loop and the SFX remain in place for Stage 5 once the latch geometry is recovered
  (BUGS&FEATS.md). Consequence: no splash records yet; hits/score work.

### 1.5 Rendering bridge

The Stage 3 scenes are unchanged in mechanism; the play scene is generated from the clean
golden frame `play_idle f1` (`tools/gen_nes_display.py play_idle 1 --name play
--mask-engine-rows`) and contains no runtime object art (boats, ships, mines, clouds are all
blank water/sky). **Since the 2026-12-17 object-layer rewrite (§11) the object layer draws the
TRUE Atari play objects as 8x16 shadow-OAM sprites** (play PPUCTRL sprite size 8x16, title
branch untouched at 8x8): clouds, target ships/explosions, wave mines, shots, player boats,
plus the type-7 "SUPER SUB" banner as streamed BG tiles. The §1.5 text that described the
Stage-4 8x8 proxy sprites (surface boats, single-glyph targets, `sx8` positions, `sc_x`
1:1 mapping) is obsolete; see §11 for the current model, art sources and NES layout.

### 1.6 Assembly routines

None added. D8 allows asm where speed requires it; the measured frame cost (§5) leaves ~2.6×
headroom, so the hot paths stay C (validated-identical to the models, per §4).

## 2. Input map (D14, PROVISIONAL — gate G2 still open)

| NES | Atari |
|---|---|
| pad0 A | fire (player 0) |
| pad0 ←/→ | player 0 move |
| pad0 START | START (console key) |
| pad0 SELECT | last-player `$04C7` |
| pad0 B | OPTION/level `$04CE` |
| pad1 A, ←/→ | player 1 fire/move |

Up/down unused. Edges are press-edge with release required for the next press (the original's
3-frame toggle latency / release-wait loop is an OS artefact and is not reproduced). START held
does not re-run INIT every frame (edge only). Controller 2 = player 1 per D14.

## 3. Build / ROM budget

`build.ps1`: scenes (`gfx_display_*`) compile into the switchable bank (`-Wf-bo1`), read under
`SWITCH_ROM(1)`; PRG limit raised 32→64 KiB (mapper 30 UNROM-style banking; **verified working in
MesenCE-MCP** — the display test's 960-byte nametable compares pass through the banked upload).
Fixed-bank guard added (`_CODE` end ≤ `$10000`). Current: ROM 65,552 B (PRG 65,536), `_CODE`
`C000-DE47`, `_DATA+_BSS` → `$047E`, free RAM 898 B, no compiler warnings.

## 4. Host parity check (`tests/host_gameplay.ps1`)

`tools/port_parity.py` compiles the shipped shared sources with `zig cc` against
`tools/host_parity.c`, runs a 340-frame scripted timeline (START, fire holds, moves, SELECT/
OPTION, two-player fire), and compares **every frame** of 115 mirrored state bytes against a
reference driver built from the validated models (`UniformSource`, `SpawnModel`,
`CollisionModel`, `FlowModel`) in the same VBI order. Latest run: **340 frames, 0 mismatching
frames — HOST PARITY PASS** (includes 9 hit events and BCD score changes, spawn/despawn,
explosion timers, decay wobble, timer/round-end fields).

## 5. Performance (Mesen profiler, dense window)

`mesen_profiler` over a 40 s real-time window with fire held (`build/stage4/profiler_dense.txt`,
2,406 frames @ 60.1 fps):

| item | cycles/frame |
|---|---|
| `game_frame` subtree (incl. scan/spawn/blit/decay/fire) | ≈ 7,400 |
| `platform_frame` → `game_render` (OAM build) | 3,284 (flat) |
| joypad poll | ≈ 300 |
| **work total** | **≈ 11,000** |
| budget (no-kernel mode-0, FEASIBILITY §4) | 25,040-25,346 free |

Per-call maxima in the window: `ob_collision_scan` 3,875; `ob_spawn` 2,037; render flat. The
rest of the frame is GBDK's vsync spin-wait. Conclusion: ~2.3× headroom under the measured
budget; no routine needs asm (D8 not invoked); Stage 5/6 have room. A 30 Hz drop was never
needed and D7 holds: logic runs once per displayed frame.

## 6. Tests

* `tests/nes_gameplay.mjs` (MesenCE-MCP, real input + RAM reads via `.noi` symbols): 21/21 PASS
  — boot attract, START→play, init values, SELECT/OPTION toggles, move+clamps (`$37`/`$C8`),
  fire rising edges/cadence window, reload lock, cooldown, target spawns, BCD score nonzero after
  hits, timer divider, forced expiry (`$3087` poke) → round end → attract + best-score copy +
  timeout re-arm `$8F00`. Output: `tests/data/nes_gameplay.json`, screenshots
  `shots/stage4/play_fire.png`. Real console tail: see §8.
* `tests/host_gameplay.ps1` → host parity (above).
* `tests/nes_display.mjs` still passes against the Stage 4 ROM (11/11: frame loop, both
  nametables, OAM, sprites/line, pacing) — re-run after the bank split.
* Known display limits (carried from Stage 3 §6 + new): play scene regenerated from `play_idle 0`
  renders the HUD text rows on a dark background (that golden frame's HUD row samples dark);
  sky-band palette coarseness unchanged; targets/shots are sprites, not the original's
  mode-4/LMS presentation; soft-sprite limit worst case as above; Mesen exposes no CHR bytes.

## 7. Playtest checklist (user runs; exact repro steps)

ROM: `roms/seawolf2.nes` (built 2026-12-16, **not play-tested**). Emulator: Mesen (or any
mapper-30/UNROM-style NES emulator). Controller: pad 0 only unless noted.

1. **Boot** → title/attract screen (converted title scene). Targets drift across the upper rows
   as sprites; nothing responds except START/SELECT/B.
2. **Press START** → play scene: two player boats on rows 21/23, four surface boats on rows
   14-17, HUD rows at the bottom (dark background — known limit).
3. **Hold RIGHT** → your boat slides right ~1 px/frame; release at the right edge → stops at
   x=$C8 (≈ NES x 200). **Hold LEFT** → stops at x=$37.
4. **Hold A** → shots rise from your boat every ~33 frames; after 4 shots the gun locks
   (reload ≈ 152 frames) then resumes; shots that reach a target row burst it (star-dither
   sprite) and the score row… (score is not drawn yet — see 8).
5. **Press SELECT** mid-play → the *other* player's boat becomes live (state check: `$04C7`
   toggles); **B** toggles the level flag (`$04CE`).
6. **Do nothing for ~99 s** → timer expires: attract returns (title screen), best score kept
   in state. (Faster check: let the round run out naturally or trust the poked expiry in the
   automated test.)
7. **Press START again** → fresh round, scores cleared, best retained in state.
8. Expect (known gaps): no on-screen score/time digits yet (Stage 5 HUD), no sound (Stage 6),
   targets are sprite proxies of the original's scrolling-row glyphs, no splash records yet.

## 8. What is deferred

* Stage 5: HUD/digit rows drawn from state, message rows ("NEXT BONUS TIME AT"), attract
  timeout window UX, full 1:1 text reflow, record/splash rendering once the latch geometry is
  recovered (BUGS&FEATS.md).
* Stage 6: APU synthesis from the 4e state flags (`gs_sound_ch3/ch4`, `$3084/$3085`, `$30B2`).
* Gate G2 (input map) confirmation by the user; D14 above is provisional.

## 9. Test output (verbatim tails)

```
GAMEPLAY PASS          (tests/nes_gameplay.mjs, 21 checks)
HOST PARITY PASS       (tools/port_parity.py: 340 frames, 0 mismatching)
DISPLAY PASS           (tests/nes_display.mjs, 11 checks, Stage 4 ROM)
BUILD OK               (build.ps1: ROM 65,552 B, free RAM 898 B, no warnings)
```
## 10. Gameplay deep-dive 2026-12-16/17 (real-input replay, real frames, negative control)

Status: **play mode verified frame-for-frame against the Atari goldens for
RNG-independent state; real captured frames match the Atari play screen art for
the player boats, HUD, shots and target/surface-boat glyph shapes; 60 Hz main
loop holds while firing.** Not human play-tested. All claims below are
*verified* unless marked *hypothesis*.

### 10.1 Method (scripts are new, owned)

* `tests/nes_replay.mjs` — own Mesen session, private ROM/NOI copies under
  `lead_probe_out/gameplay/`, real controller input via `mesen_input_override`,
  reads `sw_st`/`sw_os` at a fixed PPU scanline 200 (frame work complete, next
  pad sample still ahead), follows the trace's `input_timeline` + tail inputs,
  shifts SELECT/OPTION console edges +2 frames, aligns from the START press
  frame and the Atari `$14` boat-drift phase anchor, compares every mirrored
  byte (buckets: `game` RNG-independent / `rng` / `phase` / `scratch`).
  Writes `tests/data/nes_replay_<scenario>.json`.
  Usage: `MESEN_MCP_URL=http://localhost:9406/mcp NES_ROM=lead_probe_out/gameplay/perf.nes
  NES_NOI=lead_probe_out/gameplay/perf.noi node tests/nes_replay.mjs play_idle play_fire ...`
  (`p2_fire` needs a Mesen whose Port 2 is set to NES Controller; the workspace
  `emulators/MesenCE-MCP/settings.json` has `Nes.Port2.Type=None` and was NOT
  modified — a throwaway private Mesen copy with Port2 set was used for the run and is
  not kept in the tree; for the user playtest set Port 2 = NES Controller in Mesen).
* `tests/nes_pacing.mjs` — one PpuFrame per `mesen_step`, records the
  `game_frames` delta string for 300 frames in attract / play idle / fire held
  and 150 frames fire+left / fire+right; PASS = every delta exactly 1.
  Writes `tests/data/nes_pacing.json`.
* `tests/nes_play_frames.mjs` — boots, presses START, holds A / Left / Right with
  real input, steps real PPU frames and captures actual Mesen screenshots
  (`shots/gates/gameplay_finish/nes_*.png`) plus the OAM dump and sprite
  palette at each state label; writes `tests/data/nes_play_frames.json`.
  (Screenshots need the workspace exe instance, port 9406; the private copy
  cannot capture screenshots - unexplained.)
* `tests/nes_gameplay.mjs` now also runs the golden replay for play_idle
  (child process) so it no longer validates only against self-derived tables.

### 10.2 What was actually wrong (evidence) and the fixes

1. **Main loop ran at 30 Hz** in play (and attract). Measured with the Mesen
   profiler: title OAM build ~25.7k cycles/frame (46 `__multiply` calls),
   HUD full 73-cell scan ~5.4k, per-frame 64-entry OAM hide loop ~9.5k,
   `build_oam` ~4.8k. Fixes: title OAM hand-written asm (title-finish),
   incremental HUD scan in `src/nes/nes_hud.c` (12 cells/frame sweep + targeted
   groups, shadows), one-time OAM clear in play, redraw-on-change for shots,
   targets and player-boat sprites, shift-add 0.8x x scaling (a 16-bit multiply
   compiled to `__mulint` at ~519 cycles/call, 11 calls/frame — this broke the
   pacing gate again when the boat sprites were added; replaced by
   `x - x/4 + x/16 - x/64`). Verified: `tests/nes_pacing.mjs` PASS
   (attract/play/fire/fire+left/fire+right).
2. **START churn**: the Atari re-inits while START is held; the clean INIT frame
   is the frame after the last held-START frame. The harness skips the churn
   frames and aligns the port's START-edge frame (no sim) to it; verified by
   play_idle/move/fire/p2_fire/round_idle_expiry game=0.
3. **HSCROL counters were never written** (`src/objects.c`): wave-row scroll
   counters `$300B-$300D` and player-row counters `$300F/$3010` stayed 0.
   Added `row_scroll()` (Atari `$1277` behaviour: dir $FF decrement wrap 0->3,
   dir $01 increment wrap 3->0) and calls in `ob_move`, `ob_presentation`,
   `ob_players_move`. Verified by replay (wave counters match Atari).
4. **Play sprites were behind the background and used an unuploaded palette**:
   `oam_set` wrote prop `0x20` (behind BG, sprite palette 0 which no upload
   writes). Changed to front + uploaded palette; later split into the Atari
   colour families (below).
5. **Shot vertical position was wrong**: the Atari draws shots as PMG with the
   glyph at PMG page offset = shot life, so visible line = life; the old
   `row21*8 - life/2` put a new shot at the top. Now OAM y = life - 8 (scene
   starts at screen y=8). Derived from the disassembly ($0A35/$0A8C writing the
   glyph at `$3027,X`/`$3013,X`) and measured on
   `shots/recon/atari_trace_play_fire_reload_lock.png` (f113). Verified in the
   captured reload frame: two shots at y=160/115 for lives $A8/$7B.
6. **The two big player boats never moved**: the play background was generated
   from play_idle f1 with the boat art baked in; `title_sub_build_oam` drew the
   gold sub at a fixed x in play as well; the moving "player" sprites were 8x8
   white proxies. Fixes: play scene generator now blanks both boat rows
   (`extract_right_sub` already for the gold sub; new `clean_play_left_sub` for
   the black one, `tools/gen_nes_display.py`); the real left black sub art is
   extracted from the decoded golden frame by `left_sub_from_golden`
   (`tools/gen_nes_sprites.py` → `gfx_lsub_desc` in `gfx_sprites.c`, CHR +
   palette in bank-1 `gfx_display_lsub.c`, boot plan chunks in
   `src/nes/nes_upload.c`); runtime draws left sub (14 sprites, palette 3
   `[21,0D,2D,07]`, entries 17..30) and right gold sub (14 sprites, palette 2,
   entries 38..51) at `$308D/$308E` (0.8x mapped) in play, and keeps the static
   title sub only in attract. The title branch was left as-is (the shared
   `sub_build_oam` helper replaces only the play call site; `title_sub_build_oam`
   itself is untouched). Sprites are redrawn only when the state x changes.
7. **All `gen_nes_sprites.py` sprite tiles were encoded interleaved** (GB
   layout) while the boot upload copies CHR bytes verbatim and the NES pattern
   table is planar (8 bytes bit-plane 0, then 8 bytes bit-plane 1). Every game
   sprite (player boats, surface boats, targets, shots, bursts) was therefore
   read back scrambled — the "striped" left boat. Fixed with `to_planar()` and
   a planar `encode_tile`; verified: rendered tile 50 rows equal the extracted
   art exactly, the left sub is now a solid black hull with grey/brown trim,
   matching `shots/recon/atari_play_left_edge.png`.
8. **Sprite x was Atari 1:1** while the background is 0.8x horizontally
   (G1/G4): shots did not leave the boats, targets did not line up. Now
   `sx8()` (0.8x) for surface boats, shots and targets; targets slide in from
   the screen edge their direction byte points from (play_idle f59/f80: dir
   $01 enters left, $FF enters right; 1 Atari px per aux-reload step) with a
   signed display x.
9. **Target/surface-boat colours**: targets were blue, surface boats white.
   The Atari target band (play_idle f150, rows 7-12) is dominated by grey 0x2D
   (255 px) with 0x27/0x07/0x0D details; surface boats are the yellow boats.
   Sprite palette 1 ($3F14) is now `[0F,27,17,12]` (gold for surface-boat tiles,
   colour index 1) and sprite palette 0 entries 1..3 ($3F11, new `gfx_pal0`)
   are white/white/grey for bursts/shots/targets (prop 0x00). The 8x8 glyph
   *shapes* are real Atari data: surface boats = glyphs $0945/$094D/$0955/$095D,
   targets = the type glyph codes from the CS4 charset table, shots/bursts =
   $1F42/$1F4A/$1F52 with the $C0 mask.

### 10.3 Verification (real outputs)

* Replay, final ROM SHA-256 `8555A55E...` (see build): play_idle 410/413 frames
  game=0; play_fire 710/713 game=0; p2_fire (port 9402) 610/641 game=0;
  earlier on the same logic (pre-colour-only change) play_move 610/613,
  title_option 400/400, title_select 400/400, round_idle_expiry 6001/6004,
  all game=0. `rng`/`scratch`/`phase` differences are expected (software RNG
  policy G3; `$30B2` music step in title = phase bucket; scratch bytes not part
  of the game state).
* Pacing, final ROM: `PACING PASS` — attract 300x'1', play idle 300x'1', fire
  held 300x'1', fire+left 150x'1', fire+right 150x'1'. Before the fixes the
  same gate showed the 30 Hz pattern; on the pre-fix baseline ROM it FAILS
  (`PACING FAIL (5)`; deltas `0101...` in attract, `1010...` in play).
* Negative control, same harness on `lead_probe_out/baseline/seawolf2_baseline.nes`:
  `NES REPLAY FAIL: 0/1 scenarios with 0 RNG-independent (game) mismatches`
  (first divergence: wave counter `$300B` port 0 vs Atari 3 at f8; more rows in
  the output). So the replay check is not self-validating: it fails on the old
  build and passes on the fixed one.
* Real frames: `shots/gates/gameplay_finish/nes_{play_start,first_target,
  first_shot,first_hit,explosion,reload_lock,after_move_left}.png` + matching
  `oam_*.txt`; left sub at $308D=$37 sits at the left clamp in
  `nes_after_move_left.png` and at its initial position in `nes_reload_lock.png`.
  Side-by-side reference: `shots/recon/atari_play_left_edge.png`,
  `atari_play_idle.png`, `atari_trace_play_fire_reload_lock.png`.

### 10.4 Residual deviations (honest list)

* Targets: 8x8 single-colour glyphs. The Atari target is a multi-row glyph with
  per-type colours (mine black/grey, boats gold/brown per type) and a
  row band the NES shows as one 8x8 sprite per slot; per-type colours are not
  separately derived (the target band statistics drove one grey). Shape per
  type = CS4 charset glyph, not the composite of the target-row playfield.
* Surface boats: 8x8 single-colour glyphs, rows 14..17 (vertical PMG position
  was never captured; *hypothesis*), colour family gold.
* Target spawn x/width uses the port's 8x8 tile; the Atari glyph is wider and
  enters slightly earlier. Movement rate (1 Atari px per aux-reload step) is
  verified from the golden frames; the port displays it 0.8x.
* The replay harness skips scene-upload catch-up frames (advance 2) and the
  Atari START churn frames - documented in the harness; the port's game-frame
  sequence still matches the Atari for all compared frames.
* RNG-addressed state (target block, shots, records, latch, scores, banner,
  rounds, qualifiers, thresholds, target-row counters) differs by design (G3
  xorshift vs POKEY); `$30B2` (music step) diverges in title/idle; scratch
  bytes differ. Collision latch is the GTIA hardware input; the port uses the
  software row-band proxy (record/splash path admitted not implemented).
* Player 1 right sub now follows `$308E` in play (two-player); the attract
  screen keeps the static gold sub and the baked left sub (title unchanged).
* Fixed bank is full: the left-sub CHR + palette live in bank 1
  (`gfx_display_lsub.c`), uploaded by the boot plan with bank=1 chunks; the
  descriptor table stays in the fixed bank. ROM 65,552 B, free RAM 582 B.
  (**2026-12-17: the 8x8 object-layer items in this section are superseded by the true-object rewrite in section 11.**)

## 11. True play-object layer 2026-12-17 (user playtest fixes: ships, mines, P1 travel)

Status: implemented, built (`BUILD OK`), suite + replay green, real frames captured;
**not play-tested by the user yet**. The §10.4 object-layer residuals ("8x8 proxy ship tiles,
surface-boat PMG clouds at provisional rows, no mine rows") are superseded by §11.

### 11.1 What was wrong (user report 2026-12-17 after ROM 8555A55E)

* "ship tiles are very small": the old Stage-4 layer drew targets as one 8x8 glyph each at
  `sc_x` (1:1 byte -> x) — not the real 64x16 multi-tile/multi-colour art, and its x was a
  proxy at 1:1 scale, not the 0.8x Atari coordinate system.
* "the mines (items in the lower part of the water) are completely wrong": the old layer had
  no mines at all; the 4 PMG "clouds" `$303B-$303E` were drawn as 8x8 "surface boats" on the
  water rows — the 16x8 cloud art, colours and rows were wrong, and the wave-row mine cells
  were missing.
* "P1 Sub movement is limited on the horizontal axis (~65% right / 90% left)": the gold
  right-sub row used the fixed position/`sc_x` mapping of the 8x8 `gd_tsub` proxy art, not
  the verified `$308E` art box formula `2*px - 128` at 0.8x.

### 11.2 Model now implemented (source: `docs/PLAY_OBJECTS_SPEC.md`, verified against the traces)

* **Clouds** = PMG players P0-P3 (`$303B-$303E`, HPOS bytes): shapes `$0945/$094D/$0955/$095D`
  (8x8 bytes, 16 px wide): P0/P1 rows 12-19 (colour `$0C` -> NES 0x3D), P2/P3 rows 16-23
  (colour `$0E` -> NES 0x20); `x = 2*boatX - 96`; drift +1,+1,-1,-1 every 256 frames.
* **Target ships** = target slots 0-2, 64x16 art box from the transport tables
  `$2556/$2566/...` by type (1/2, 3/4, 5, 6, 7a/7b/7c by ctr `$40`/`$80`), explosion types
  8/9/A = `$25C6/$25E6/$25D6`; the 9/A art is the previous type's art on the `timer==8` frame
  (1-frame copy lag in `$0DD7`); box x = -64 (dir +1) / 320 (dir `$FF`), +-2 per ctr delta,
  frozen when dir=0 after a hit. Normal arts (1-6, 8) palette 2 (brown/grey/gold);
  inverse arts (7, 9, A) palette 3 (brown->3, grey->2, black->1).
* **Wave mines** = 3 wave-row pairs (rows 13-18): mine cells at template offsets
  47+10n (pairs 0/2, templates `$287A`/`$2AFA`) and -73+10n (pair 1, template `$2A32`);
  `x = 8*(cell - LMS) - 32 + 2*c`, visible art `x+2..x+11`; LMS-template `k` tracked by the
  row-counter wraps (+1 pairs 0/2 on prev 0, -1 pair 1 on prev 3) and the `$307B` wrap
  (pairs 0/2 -40, pair 1 +40); up to 8 cells per pair.
* **Shots**: slots 0-3 = P0 missiles (black `$00`, palette 3), slots 4-7 = P1 players (gold
  `$2A`, palette 1 = 0x27); glyph band from the shadow life (`$90`: 4x5, `$68`: 2x5,
  else 2x4); `x = 2*shotX - 96`; hidden when shadow < 16; 8x16 sprite pairs.
* **Subs**: left black `$308D` / right gold `$308E`, art box x = `2*px - 128` (0.8x mapped),
  art origin 3 px (left, `x0=48`) / 2 px (right, `x0=152`) inside the 64x16 box; 7 sprite
  columns each (rows 159-174 / 175-190 -> NES scene y 167 / 183).
* **Type-7 banner**: `$30A5 = $20` on a type-7 spawn; Atari DL rows 19-20 mode 4 with
  CHBASE `$20` inverse cells `$C0-$CF` (black on water), frame y 144-159, x = 8*code byte;
  NES rows 152-167, cols 9-23 -> streamed BG patch (25 tiles, 30-byte map+attr restore).

### 11.3 NES implementation

* Play scene uses **8x16 sprites** (`PPUCTRL` bit 5 set in the play branch of
  `nes_display.c`; the title branch stays 8x8 — title checks untouched). OAM map (63):
  0-7 shots, 8-25 ships (3 slots x 6 columns), 26-40 mines (3 pairs x 5 columns),
  41-48 clouds (4 x 2), 49-55 left sub (7), 56-62 right sub (7), 63 hidden.
* `src/nes/gfx_display_lsub.c/.h` (NEW, generated): 176 art tiles in bank 1 loaded by the
  existing boot plan at tile 48 (`gfx_lsub_chr`; `nes_upload.c` unchanged), plus the
  descriptor tables (`gfx_ship_base/ncol/xmin/prop`, `gfx_type_art`, `gfx_cloud_base`,
  `gfx_lsub_clip`, `gfx_psub_clip`, `gfx_mine_clip`).
* `src/nes/gfx_display_playobj.c/.h` (NEW, bank 1): the whole per-frame play object pass
  (`playobj_frame`): shots/ships/mines/clouds/subs, the trackers and 0.8x coordinate helpers
  (`x_atari`: q=(x*205)>>10, r=x-5q, X=4q+{0,1,2,2,3}[r]) called via `SWITCH_ROM(1)` from
  `play_objects()` in `nes_display.c`. 8-bit `k` state (`po_*`) lives in `nes_display.c`.
* `tools/gen_nes_sprites.py` (rewritten): extracts the art from the verified Atari sources
  and emits `gfx_display_lsub.*` + `gfx_sprites.*` (15 empty title-range tiles and the
  palettes: pal0 [3D,20,0F], pal1 [0F,27,17,12], pal2 [21,2D,07,27], pal3 [0F,0D,2D,07]).
* `tools/gen_nes_display.py`: play scene keeps blank object rows (scene regenerated from
  the clean golden frame); `build_play_banner()` reads `$26E6/$270E` + charset CS2, verifies
  inverse cells over pure-water BG cells and appends the 25 banner tiles + map/attr restore
  arrays (`gd_play_banner_map/restore`; play CHR 127 tiles, loose `gd_play_oam`/`gd_play_scroll`
  legacy arrays remain for `tests/nes_display.mjs`).
* `nes_display.c`: play branch clears all 63 OAM entries once, builds the object layer and
  runs `banner_sync()`/`banner_plan_done()` (upload plan of 2 chunks when `$30A5` toggles;
  shown while `$30A5 != 0` at the next vblank); title branch (`title_anim_*`,
  `title_build_oam`, `title_sub_build_oam`) untouched.
* `src/objects.c`, `src/game.c`, `src/game_state.c`, `src/nes/nes_hud.c`, `src/nes/nes_sound.*`
  NOT changed by this task (HUD already renders the Atari text rows; sound-2's finished
  `nes_sound.c` is in the same build).

### 11.4 Verification (real Mesen frames; workspace exe on port 9426, `--nes.port2.type=NesController`, `settings.json` unchanged)

* `./build.ps1` -> `BUILD OK`; `_CODE` $C000-$F53E 13630 B (~2.6 KB free), `_CODE_1` 13483 B;
  free RAM 486 B; ROM 65552 B, sha256 `4D981DD5B04D8795F37C5E42595E547A836DA836A7EE4248648823AFF61DD29C`.
* Suite on this ROM (see `lead_probe_out/gameplay2/finalruns/`): host gameplay parity PASS,
  `nes_smoke`, `nes_display`, `nes_flow`, `nes_pacing` (every game_frames delta 1 over
  300/300/300/150/150 frames attract/play idle/fire/fire+left/fire+right), `nes_title_pixels`
  (26/26; 13 title checks incl. 8x8 title OAM, 13 play checks incl. the new PPUCTRL 8x16 and
  63-entry OAM map), `nes_gameplay` (incl. golden replay play_idle 120 frames), `nes_play_frames`,
  `nes_replay play_idle play_move play_fire` game=0 phase=0 (rng divergences by design),
  `nes_sound` PASS on the merged tree (finished sound-2 driver included; 13/13 APU
  frame states match).
* Real frames + OAM dumps: `shots/gates/gameplay_finish/v2/` (captures.json,
  shots_captures.json, t7_capture.json): P0/P1 travel at px 0x37/0x96..0xB5/0xC8
  (subs at x -16.. / 152.. / 216..), shots (P0 black, P1 gold, both in one frame),
  ship types 1-6, type 7 art a/b/c at ctr 9/0x44/0x84, explosions 8/9/10, banner
  "SUPER SUB" (30-frame window), 2-player mode/flow, plus a title frame.
* Aligned vs Atari at `play_idle` record 412 (capture `play_idle_rec412[_next].png` from
  `lead_probe_out/gameplay2/replay_cap.mjs`, Atari reference
  `assets/atari/extracted/play_objects/reconstructed_play_idle_412.png`; 0.8x frame
  convention, arms `cmp_replay_idle_412_*`): **sub rows silhouette mismatch 2 / 1041 ink px**
  (both subs, positions & art match), horizon/sky 0 mismatch; mine rows mismatch 534 px
  (see residuals — wave-mine k phase); ship rows differ because the target RNG state is not
  Atari-identical (out of scope by user rule).
* P1 travel was measured with real pad 1 input (`mesen_input_override` port 1): px1 moves
  160 -> 0xB5 -> 0xC8 and back to 0x37 within the Atari clamps (`$308E` clamp 0x37..0xC8);
  the gold sub origin follows 2*px1-128-2 (x 152 / -16 / 216), 7 columns each, first/last
  columns clipped at the screen edges via the clip tiles.
* Negative control: old ROM 8555A55E (`lead_probe_out/sound2/pre_fix_8555A55E.{nes,noi}`)
  run through the same real-input idle start: `shots/gates/gameplay_finish/v2/nes_old_play_idle.png`
  (+ `old_capture.json`): shows the old 8x8 glyph targets, 8x8 cloud "surface boats" and no
  mine rows — i.e. the defects the user reported, reproduced on the old ROM only.

### 11.5 Residual deviations (honest list)

* **Wave-mine k phase**: at the aligned `play_idle` record 412 the port draws pairs 0/2 at
  OAM x 126/190/254 (k=24) where the trace-derived k=26 puts them at xa_to_nes(142/222/302) =
  114/178/242 (shift ~13 NES px = ~2 coarse steps), and pair 1's row (trace k=-25 -> frame
  x 70/150 -> NES 56/120) has no columns at that state. Simulating the §11.2 tracker rules
  over the trace gives exactly k=[26,-25,26] at record 412, so the rules/state are right but
  the port's tracker starts at the first *rendered* play frame, after the 19-22 frame play
  scene upload (it misses the coarse wraps during the upload). Not fixed in this pass
  (found in the final aligned visual compare); candidate fix: reset the tracker from the
  round-INIT state while `up_active` is still set, then re-check record 412 and re-run the
  suite. Gameplay state parity is unaffected (`game=0`).
* Sub-pixel 0.8x phase: object art columns are fixed 4/5-sampled bitmaps; positions/origins
  match the verified formula, but a per-frame resample could differ by +-1 px at some x.
* Left-edge partial columns: ships entering from the left skip the <8 px partial first column
  (no left clip art; at most 7 px for a few frames). Mines and subs have left clip tiles.
* Shots: hidden when shadow < 16 (last <=4 frames of the top sliver); the 8-frame mine-hit
  cell bursts (record cells `$B5/$B6` at the hit x) are not drawn (their x is not derived
  from state); target explosions 8/9/A are drawn (with the 9/A 1-frame art lag).
* Banner: streamed BG patch through the vblank upload plan, so it appears/clears up to 1
  frame after `$30A5` changes; no left/right scroll clipping of the banner (Atari code
  bytes 0x3C-0x40 fixed, x = 8*code = cols 9-23 -> fits the 256 px width).
* 8-sprite/line: when both players fire at the same band a 9th sprite can land on a line
  (one column dropped for those scanlines); clouds alone use 8/8 slots. Matches the
  original's 8-sprite class.
* `tests/nes_display.mjs` still parses the legacy generator `gd_play_oam` (4 entries, not
  the runtime OAM map, which the new play-OAM block of `tests/nes_title_pixels.mjs` checks).
* Select/OPTION console keys remain pad-0 only (D14 provisional; unchanged).

## 12. Round 3 (gameplay-3): true collisions, title gating, mine art

**Collision model.** The lane-band proxy is replaced by the GTIA P/M-vs-playfield latch
(`docs/PLAY_COLLISION_SPEC.md`): `$3095-$309C` hold the collisions of the previous displayed frame
(`$D000-$D007` copy + HITCLR); `src/nes/gfx_display_collide.c` (bank 1, art tables in `src/collide_art.h`
from `tools/gen_nes_sprites.py`) evaluates the shot glyph (missiles and players alike: 2 units at
shadow >= $90 else 1; 5 rows at shadow >= $68 else 4; top y = shadow-16; left unit = shotX-48) against
the Atari playfield art of the target lanes (10 target arts x 16 codes; CH4 glyph rows) and of the mine
strips (B5/B6/B7, 8 copies of 40 units, timer blue). Pattern 1/2/3 -> PF0/PF1/PF2, inverse pattern 3 ->
PF3. Slots with shadow >= $9A are skipped (scan guard). The scan (`src/objects.c`) is the 6502 loop:
latch != 0, v = shadow+4, guard $9E, bucket by `$1F5A`; Y<3 hits a target only when type < 8 (the
disassembly tests only the type byte, an empty slot has type 0), score in BCD, type 8 / dir 0 / timer 8,
consume; Y>=3 needs latch & 8 and writes the playfield record (ptr = word at `$051F+$15D4[Y]` + delta,
delta = (shotX-$20)>>2, life $10) and consumes the shot. Record blit: two `$12E3` calls per frame;
at life 0 the ptr pair is cleared; the port keeps `$305A/$3062` (ptr), bucket, and marks the mine copies
covered by the ptr-2..+2 and +/-40-cell windows in `gs_wave_dead`; those copies stay destroyed until INIT
(as the Atari strip is restored by INIT). Bursts 4F/50/51/52 are drawn as sprites for both windows while
ptr != 0. Destroyed copies are removed from the latch too. Verified with `tools/port_parity.py` (340 frames,
0 mismatches; reference updated to the true model) and the real-Mesen probe (hits in lanes 0/1/2, 7
records, misses still expire; old ROM: 8 hits all lane 2, 0 records).

**Trackers.** `gs_ship_xb`, `gs_wave_k`, `gs_wave_dead`, `gs_rec_active` are maintained inside the existing
move/presentation/spawn/scan code (the standalone tracker pass was removed: 960 cyc/frame, 900 B), so scene
uploads no longer lose scroll steps and the display and latch share one truth.

**Title gating.** `ob_players_move`/`ob_fire` return when mode != 0; the latch is zeroed in attract.
Verified: 300 frames of A on the title change only attract-simulation bytes and music; ammo, cooldown,
reload, player X, SFX and the HUD nametable rows are unchanged; L/R do not move the player.

**Mine art.** `build_mine_art()` now derives the 8x12 mask from the user mask (`C:\Temp\mine.png`): the
6-px capsule-end rows are copied 1:1 at columns 1..6, other rows use the 0.8x column sampling; the
generator asserts the result equals the user mask. Root cause: the old left-sample of the 10-px bounding
box shortened the capsule ends (`..#####.` instead of `.######.`).

**Residuals.** (1) 60 Hz pacing still fails on a few fire frames (tests/nes_pacing: play idle/attract/right
pass, fire held 1 stall/300, fire+left 3/150); the exact latch (3.5-5.7k cycles with 4 shots alive) plus the
record/burst and mine redraw exceed the frame on some frames. The frame budget is the blocker: bank 1 is
16,143/16,384 and `_XINIT` ends at 0xFEED (275 B fixed free). A next-presentation mine precompute was
reverted (bank-1 overflow). (2) `tests/nes_title_pixels.mjs` / `nes_gameplay.mjs` / `nes_play_frames.mjs`
still assert the round-2 play-OAM layout and proxy behaviour and are not updated. (3) The round-3 evidence
is in `shots/gates/gameplay_finish/v3/EVIDENCE.md`; ROM SHA-256
`F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D`.
