# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 · **Branch:** working tree only (Stage 2 task leaves changes
uncommitted for the lead; earlier stages were committed on `qwen4-test` through `92033ab` + the
step-7 spec commit). **Phase: Stage 1 complete; Stage 2 complete** (scaffolding, build, asset
pipeline, booting title ROM, Mesen smoke test). **ROM built but not play-tested.** Gate G2
(input mapping) still open; G3 decided.

## Current state

- **Stage 1 (done):** steps 1-7 - symbols map, state captures, 11 per-frame traces, RNG/spawn/
  collision/movement/flow/sound models (all lead-verified, 0 mismatches), asset extraction + G1
  font fit + palette fit, live sound inventory, `docs/ATARI_RE_SPEC.md`.
- **Stage 2 (done, 2026-12-16, working tree):** `build.ps1` (lcc `-mmos6502:nes`, `-Wl-j -Wl-m`,
  header patch, size/RAM/map/.noi checks); `src/` skeleton (`platform.h`, `config.h`, `main.c`,
  `game.c`, `nes/nes_boot.c`, `nes/nes_input.c`); asset pipeline `tools/extract_title_frame.py` +
  `tools/gen_nes_art.py` -> committed `src/nes/gfx_title.{c,h}`; `roms/seawolf2.nes` (32,784 B,
  PRG 32,768; `_CODE C000-D875`; free RAM 1,178 B) boots to the converted title; smoke test
  `tests/nes_smoke.mjs` PASS (frame loop, `sys_time`, nametable bytes, input override,
  screenshot). Details + real outputs: `docs/STAGE2_BUILD.md`.
- **Gates:** G0 = option A (default mapper, CHR-RAM, no raster kernel); G1 = 0.8x art, fonts 1:1
  (Stage 2 deviates for the title's multi-label rows - see `docs/STAGE2_BUILD.md` §5); G3
  decided (equivalent RNG); **G2 open** (NES input mapping, D14 proposal: A=fire, B=OPTION).
- **Docs rule (user, 2026-12-15):** keep HANDOFF/PROGRESS and the step's own doc updated in the
  same change as the work; do not edit `AGENTS.md`/`PORTING_PLAN.md` for status.
- **Commits (user, 2026-12-15):** commit+push after every successful task on `qwen4-test`. The
  Stage 2 task brief forbade commits, so Stage 2 sits uncommitted in the working tree.

## Next steps (stage order)

1. **Stage 3 display engine:** renderer against the validated display model; resolve the real
   title screen layout (the static image's DL/LMS do not describe the captured screen - see
   `docs/STAGE2_BUILD.md` §5); 1:1 text layout per `docs/atari_text_fit.md`; sprites/PMG.
2. **Stage 4 playable core** (~first playable ROM): input mapping (gate G2), player/objects/
   collision from the stage-4 models; wire `src/nes/nes_input.c`.
3. **Stage 5 flow:** attract/title/high-score/rank screens, message rows; **Stage 6 sound**;
   **Stage 7 polish**.

## Open items

- Stage 2 limits (all in `docs/STAGE2_BUILD.md` §5): title picture taken from the Stage 0
  capture (static screen RAM lacks it); text rows 0.8x this stage; 3 palette merges; Mesen
  does not expose CHR bytes nor a trustworthy palette-RAM read.
- Step 4 model questions and §13 open questions unchanged (see `docs/atari_symbols.md` §13,
  `docs/ATARI_RE_SPEC.md`).
- `docs/atari_states.md` §2.4 / `PORTING_PLAN.md` §2.3 "targets don't spawn in attract" is still
  wrong per the step-3 trace (attract spawns demo targets).
- Builder notes: Mesen started/stopped by the Stage 2 task (PID 3708) and stopped; no
  AltirraBridgeServer/Gearboy running.

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan (original) | `PORTING_PLAN.md` |
| Stage 2 build/pipeline/smoke | `docs/STAGE2_BUILD.md`, `build.ps1`, `tests/nes_smoke.mjs` |
| Address map (step 1) | `docs/atari_symbols.md`, `assets/atari/extracted/atari_symbols.json` |
| State captures / traces / models | `docs/atari_states.md`, `docs/atari_traces.md`, `docs/atari_models.md` |
| Stage 0 report | `docs/FEASIBILITY.md` |
| Text fit / palette fit | `docs/atari_text_fit.md`, `assets/atari/extracted/palette_fit.json` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| Tools list | `tools/README.md` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy process you started.