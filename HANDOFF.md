# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it). **Last updated:** 2026-12-17 (NES polish second playtest follow-up).

## Current status

- **Phase 1 (NES): accepted** by the user (final playtest 2026-12-17 on F21ED900).
- **NES polish in progress on branch `qwen4-test`** (working tree, not committed) for the
  user's playtest reports after acceptance.
- **Current ROM:** `roms/seawolf2.nes`, 65,552 B, SHA-256
  `AE77A6EC934F80BF4ECE258F8063136079575D77D94B92D4006E9212AA5ACA28` (built 2026-12-17).
  `./build.ps1`: BUILD OK; fixed bank `_CODE` C000-F990; bank 1 free 241 B; bank 2 5,981 B
  used / 10,403 B free; internal RAM free 201 B.
- User confirmed the first bonus message layout in play 2026-12-17 (`[x]`). User playtest
  pending for the remaining `[~]` bullets. One item is open (`[ ]` mines).

## What changed in this follow-up (second playtest report)

1. **Bonus message left-aligned and threshold digits trimmed** (`src/nes/nes_hud.c`,
   `tools/gen_nes_display.py`): the row was 23 cells at NT row 20 cols 0..22 with only 4
   threshold digits. Now 25 cells at cols 4..28: 19-char text cols 4..22 + six BCD digits
   cols 23..28 (`$30AF`, `$30AE`, trailing `00` -> e.g. `009500`), matching the Atari's
   centred 25-char message. HUD count 73 -> 75; HUD_CELLS updated; title and play scenes
   regenerated. `tests/nes_flow.mjs` now checks the new span/value. User confirmed the
   first bonus message looks right.
1b. **Second bonus message cut off (middle blank)** (user screenshot; root cause found):
   the type-7 SUPER SUB banner covers NT rows 19-20 cols 9..23, overlapping the bonus
   message row (NT row 20 cols 4..28). Hiding the banner restored the plain play tiles and
   erased the message under it; the HUD shadow still thought those cells were current, so
   they were not repainted. Fix: `nes_display.c` `banner_plan_done()` calls
   `hud_invalidate()` when the hide plan completes (`!play_banner_shown`); the show plan
   does not invalidate. Reproduced and verified in real Mesen; `tests/nes_flow.mjs` adds a
   ST_BANNER show/hide check that the full message + 6 digits return: FLOW PASS.
2. **Title art swaps mid-screen; motorboats scroll backwards** (`tools/gen_nes_titlefams.py`,
   `src/nes/gfx_titlefams.c/.h`, `src/nes/title_fams.c`, `src/nes/nes_display.c`):
   `title_fams.c` now drives boat x from the Atari trace too. The generator emits
   `gd_tf_motion[3][1100]` (per-frame S deltas for visible rows 6/8/10, packed 4x2 bits) and
   the 19 LMS repoint jumps; `tf_step` updates x in 1/5 NES-px units (0.8 px/frame) at the
   same frames as the art events. The fixed-bank one-way `title_anim_step` was removed;
   `title_boat_x` is shared runtime state. All 25 art events now fire with the boat fully
   off-screen (old and new art) and C/D face their motion.
3. **Lower-layer mines appear to disappear** (`[ ]` open): not reproduced in a 560-frame
   real-Mesen probe (OAM complete, no PPU scanline drop, clip CHR verified). The renderer
   follows the Atari dead-cell mask; the Atari record blit zeroes two 5-cell windows and
   leaves permanent gaps. **Need the user's repro details** (single/two-player, firing or
   not, whether the gap is permanent) before changing anything. Details in `BUGS&FEATS.md`.

## Verification (lead, real MesenCE-MCP on port 9411; stopped)

- `python tools/gen_nes_titlefams.py`: motion table 4400 frames, 19 jumps, 44 tiles.
- `python tools/gen_nes_display.py play_idle 1 --name play --mask-engine-rows` and
  `title_attract 1 --name title --mask-engine-rows --emit-text`; regenerated scenes.
- `./build.ps1`: **BUILD OK**, ROM 65,552 B, bank guards pass.
- `MESEN_MCP_URL=http://127.0.0.1:9411/mcp node tests/nes_flow.mjs`: **FLOW PASS**
  (row 20 text cols 4..22, six live digits 23..28, full message restored after a type-7
  banner show/hide, 25-cell blank on latch clear, all HUD checks).
- `node tests/nes_title_fams.mjs 1300` and `... 4200`: **TITLE FAMS PASS** (all 25 events,
  family/descriptors/tiles, boat x at frames 100/117/280/300/541/600/1000/2000/3000/4000,
  old+new art off-screen at every event).
- `tests/data/nes_flow.json` refreshed by the flow run. Temporary probes deleted.

## How to run / next steps

- Build: `./build.ps1` (cross-process mutex). Mesen flags and the suite details:
  `archive/nes/HANDOFF.md`. Tests accept `NES_ROM`/`NES_NOI`/`MESEN_MCP_URL`.
- Tests changed/added: `tests/nes_flow.mjs`, `tests/nes_title_fams.mjs` (new).
- The user runs playtests: hand over `docs/PLAYTEST.md` plus the `[~]`/`[ ]` items in
  `BUGS&FEATS.md`; mark `[~]` -> `[x]` only after the user confirms.
- NES technical debt (pacing stalls, stale suite on F21ED900, sound gate not re-run on the
  final, title art families beyond the trace, 2P full flow not played by a person, etc.) is
  in `archive/nes/HANDOFF.md` "Technical debt / open items" — unchanged by this polish.
- Subagent workflow note: the user asked (2026-12-17) for subagents at **low** reasoning
  effort and DeepSeek via `opencode-go` after the default provider's quota was exhausted.
