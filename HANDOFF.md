# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it). **Last updated:** 2026-12-17 (NES phase closed, docs archived).

## Project status

- **Phase 1 (NES): COMPLETE and ACCEPTED by the user** - final playtest 2026-12-17: "All
  playtests are green." Final ROM `roms/seawolf2.nes`, 65,552 B, SHA-256
  `F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D` (built 2026-12-17).
  NES work was committed and pushed on branch `qwen4-test` at the user's instruction.
- **NES phase docs are archived in `archive/nes/`:** `HANDOFF.md` (deliverables, verification,
  **technical debt / open items**), `PROGRESS.md` (full history), `BUGS&FEATS.md` (all
  user-confirmed items `[x]`), `PORTING_PLAN.md` (the NES plan), `NEXT_SESSION.md`.
- **Technical base kept at root (shared with later phases):** `docs/` (`ATARI_RE_SPEC.md`,
  `atari_models.md`, `atari_traces.md`, `atari_states.md`, `PLAY_OBJECTS_SPEC.md`,
  `PLAY_COLLISION_SPEC.md`, `STAGE*_*.md`, `TITLE_ANIMATION_PLAN.md`, `PLAYTEST.md`,
  `VERIFICATION_POLICY.md`), `tools/`, `tests/`, `src/`, `assets/atari/extracted/`,
  `build.ps1`. Git-ignored local toolchains/artifacts: `gbdk/`, `emulators/`, `xex/`,
  `build/`, `roms/`, `shots/`, `lead_probe_out/`.

## Next phase

- `PORTING_PLAN.md` (NES, archived) specified **Phase 1 NES only**. Per `AGENTS.md`/README the
  next phase is **Game Boy (GBC/DMG)**; it has **not started** and needs the user's go-ahead and
  its own plan (e.g. `GB_PORT_PLAN.md`). No GB sources, build script (`build_gbc.ps1`) or tests
  exist yet; `gbdk/` and `emulators/gearboy/` are local toolchains (see `info/GBDK_BUILD_NOTES.md`,
  `info/GEARBOY_NOTES.md`). GBC/DMG share one source tree behind `src/platform.h`.
- If the user instead asks for **NES polish**, read `archive/nes/HANDOFF.md` "Technical debt /
  open items" first. Summary: pacing stalls on F21ED900 while firing (fire held 1/300 frames,
  fire+left 3/150; attract/play idle/fire+right pass) from frame-budget overrun; the NES test
  suite is stale on F21ED900 (`nes_title_pixels` play OAM, `nes_gameplay`, `nes_play_frames`)
  and smoke/display/flow/replay/sound were not re-run on the final ROM; sound gate last full
  run was on 3B9A7DF8; mine real-frame pixel comparison not recorded; burst left-edge clip; four
  bonus-message/HUD follow-up items were closed by the user's final all-green verdict without a
  dedicated code change; older residuals (title f1 art only, rank/high-score text baked, GTIA
  P/M overlay, 2P full flow not played by a person, sound approximations; RNG accepted).

## How to run (NES, if resumed)

- Build: `./build.ps1` (BUILD OK; cross-process mutex). Mesen flags and test commands are in
  `archive/nes/HANDOFF.md`. Tests accept `NES_ROM`/`NES_NOI`/`MESEN_MCP_URL`; start your own
  Mesen on a free port and stop the PID you start. Two-player needs Port 2 = NES Controller.
- Rules: `AGENTS.md` (orchestrator verifies every subagent result, fresh subagents when the user
  asks, the user runs playtests, no commits unless the user asks, evidence under `shots/gates/`
  + `lead_probe_out/`).
