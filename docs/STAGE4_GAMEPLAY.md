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
counterpart lives beside it: per-target display x (`src/nes/nes_display.c`, 3 bytes) and the
dirty-tile/OAM scratch. RAM cost of the port: `_DATA`+`_BSS` end at `$047E`, **898 B free** of
2048 (build.ps1 prints it).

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

The Stage 3 scenes are unchanged in mechanism; the play scene was **regenerated from a clean
golden frame** (`tools/gen_nes_display.py play_idle 0 --name play`) so no live targets/shots are
baked into the background. The Stage 4 object layer draws the ported state as shadow-OAM sprites
(`tools/gen_nes_sprites.py` → `src/nes/gfx_sprites.c`; tiles are byte-exact extracts: PMG glyphs
`$0945/$094D/$0955/$095D`, shot shape `$1F42` masked `$C0` exactly as `$0A3E` does, burst shapes
`$1F4A/$1F52`, target glyphs = mode-4 charset `$3800` glyphs `02/03/12/13/20/21/26` chosen by eye
from the charset render — provisional, the original's exact on-screen glyph mapping rides the
unrecovered LMS-window mechanism):

* player boats at `$308D/$308E`, rows 21/23; surface boats `$303B-$303E`, rows 14-17 (provisional
  rows); shots: 8 slots, y = row21 − min(120, life>>1) (Stage 3 mapping); targets + their
  explosion states at rows 7/9/11;
* x mapping = Stage 3's `sc_x` convention (Atari byte 1:1 into NES x, clamped 0-248);
* target display-x is a port-side proxy advanced by the validated movement model's step events
  (aux reload edge, signed by the slot dir byte), spawn at centre, clamped 8..240;
* ≤ 17 sprites total; per-scanline count checked ≤ 8 by the display test (worst case can exceed
  on paper — same 8/line class the original has; documented in §6).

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