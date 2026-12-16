# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 · **Branch:** working tree only (Stage 2 + Stage 3 tasks leave
changes uncommitted for the lead; earlier stages committed on `qwen4-test` through `92033ab` +
the step-7 spec commit). **Phase: Stage 3 complete** (display engine: static title + play scenes,
dirty-tile streamer, shadow-OAM PMG set, palette/attribute pack, Mesen display test). **ROM built
but not play-tested.** Gate G2 (input mapping) still open; G3 decided; G0 = option A.

## Current state

- **Stage 1 (done):** symbols map, state captures, 11 per-frame traces, RNG/spawn/collision/
  movement/flow/sound models (lead-verified, 0 mismatches), asset extraction + G1 font fit +
  palette fit, live sound inventory, `docs/ATARI_RE_SPEC.md`.
- **Stage 2 (done):** build + asset pipeline + booting title ROM + `tests/nes_smoke.mjs`. See
  `docs/STAGE2_BUILD.md`. Its `gfx_title.{c,h}` are superseded by Stage 3 and archived to
  `archive/stage2_gfx/`.
- **Stage 3 (done, 2026-12-16, working tree):** `tools/gen_nes_display.py` decodes a golden
  display state to NES CHR/nametable/attributes/palettes + shadow-OAM; `src/nes/nes_display.{c,h}`
  uploads scenes, streams dirty tiles (≤16/frame) and loads shadow OAM; `disp_scene` toggles title
  ↔ play on Start. `roms/seawolf2.nes` 32,784 B (PRG 32,768; `_CODE C000-F3C0`; free RAM 1,105 B).
  `tests/nes_display.mjs` PASS (11 checks). Details + real outputs: `docs/STAGE3_DISPLAY.md`.
- **Gates:** G0 = option A (no raster kernel); G1 = 0.8× art / 1:1 text (text cols 32-39 dropped,
  see STAGE3 §6); G3 decided; **G2 open**.
- **Docs rule (user, 2026-12-15):** keep HANDOFF/PROGRESS and the step's own doc updated in the
  same change as the work; do not edit `AGENTS.md`/`PORTING_PLAN.md` for status.
- **Commits (user, 2026-12-15):** commit+push after every successful task on `qwen4-test`. The
  Stage 2/3 briefs forbid commits, so they sit uncommitted in the working tree.

## Next steps (stage order)

1. **Stage 4 playable core** (~first playable ROM): input mapping (gate G2), player/objects/
   collision from the stage-4 models; wire `src/nes/nes_input.c`; drive `disp_set_tile` from the
   game state for the moving rows (STAGE3 §3).
2. **Stage 5 flow:** attract/title/high-score/rank screens, message rows, full 1:1 HUD reflow.
3. **Stage 6 sound**; **Stage 7 polish**.

## Open items

- Stage 3 limits (all in `docs/STAGE3_DISPLAY.md` §6-§7): 3 unresolved GTIA values ($04/$24/$2A,
  documented medians used); text cols 32-39 dropped; fine scroll quantised to the tile grid;
  hardware OAM shot-slot readback 0 in Mesen (generated/shadow tables verified, on-hardware shot
  position not confirmed); Mesen exposes no CHR bytes.
- Step 4 model questions and §13 open questions unchanged (`docs/atari_symbols.md` §13,
  `docs/ATARI_RE_SPEC.md`).
- `docs/atari_states.md` §2.4 / `PORTING_PLAN.md` §2.3 "targets don't spawn in attract" is still
  wrong per the step-3 trace.
- Builder notes: Mesen started/stopped by the Stage 3 task; no AltirraBridgeServer/Gearboy running.

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan (original) | `PORTING_PLAN.md` |
| Stage 3 display engine + budgets | `docs/STAGE3_DISPLAY.md`, `tools/gen_nes_display.py`, `tests/nes_display.mjs` |
| Stage 2 build/pipeline/smoke | `docs/STAGE2_BUILD.md`, `build.ps1`, `tests/nes_smoke.mjs` |
| Address map (step 1) | `docs/atari_symbols.md`, `assets/atari/extracted/atari_symbols.json` |
| State captures / traces / models | `docs/atari_states.md`, `docs/atari_traces.md`, `docs/atari_models.md` |
| Display model state (Stage 3 input) | `docs/display_model_state.json` |
| Stage 0 report | `docs/FEASIBILITY.md` |
| Text fit / palette fit | `docs/atari_text_fit.md`, `assets/atari/extracted/palette_fit.json` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| Tools list | `tools/README.md` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy process you started.