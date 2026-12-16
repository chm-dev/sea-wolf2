# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-15 · **Branch:** `qwen4-test` (commits pushed to `origin`; user asked
for a commit+push per finished task) · **Phase:** **Stage 1 complete** (steps 1-7 done, models/assets/sound/spec all
lead-verified; commits through `92033ab` + the step-7 spec commit). Next: Stage 2
scaffolding/build/smoke + first converted-title NES ROM. Gate G2 (input mapping) awaits the
user; G3 decided (equivalent RNG generator).

## Current state

- **Step 1 (done):** `docs/atari_symbols.md` (address map, 29 routines, DLI/VBI architecture,
  13 open questions in §13), `assets/atari/extracted/atari_symbols.json`,
  `tools/atari_live.py`, `tools/atari_verify_anchor.py`, `tools/atari_xref.py`.
- **Step 2 (done):** `tools/atari_states.py` deterministic real-input state-capture runner,
  14 scenarios, manifest `tests/data/atari_states.json`, `docs/atari_states.md`.
- **Step 3 (done, 2026-12-15):** `tools/atari_trace.py` — 11 per-frame trace scenarios, each
  from a fresh boot (imported `atari_states.Runner.boot()`), real input only, compact diff
  capture of 8 RAM regions + boundary hw samples; goldens `tests/data/atari_trace_<name>.json`
  (11), screenshots `shots/recon/atari_trace_*.png` (27, sha256 in JSON), findings in
  `docs/atari_traces.md` (+ §8 second half, §9 lead verification). Full run ≈18-19 min.
  Key results: POKEY RANDOM is 4 call sites (`$0C0F/$0C1D/$0C30/$0C87`); `$14` does NOT gate
  spawns; attract spawns demo targets; `$3089` = write-only play-seconds counter; title rank
  re-point at recorded frame 85; attract re-init at frame 3,554; `RELOAD` label at `$05B4`
  on lock frames; second START restarts the round (holding START re-runs INIT_SHARED).
- **Step 4 (in progress):** 4a done - `tools/rng_model.py`, `spawn_model.py`,
  `spawn_validate.py` (100% agreement, 463,260 bytes, exit 0, lead-verified). 4b done -
  `tools/collision_model.py`, `collision_validate.py` (0 mismatches / 2,007,460 bytes,
  122 collision events, 11 goldens, exit 0, lead re-ran twice, deterministic). 4c done - `tools/movement_model.py`, `movement_validate.py`
  (0 mismatches / 2,123,718 bytes, 11 goldens, exit 0, lead-verified; per-frame display
  model state in `docs/display_model_state.json`). 4d done - `tools/flow_model.py`, `flow_validate.py` (0 mismatches; rank re-point writer
  closed). 4e done - `tools/sound_model.py`, `sound_validate.py` (0 mismatches / 88,284
  bytes; POKEY register schedule report-only; live POKEY inventory is step 6). **Step 4
  complete** (4a-4e all lead-verified, exit 0, 0 mismatches on the 11 goldens).
- **Gates:** G0 = option A (default mapper, no raster kernel; CHR-RAM); G1 = 0.8x for
  gameplay art/sprites, fonts 1:1 + 256-px text fit; **G3 decided 2026-12-15: equivalent
  software RNG generator preserving call-site odds is accepted** (no POKEY LFSR exactness);
  **G2 open** (NES input mapping, D14 proposal: A=fire, B=OPTION, START/SELECT as themselves).
- **Docs to keep updated every step (user, 2026-12-15):** HANDOFF, PROGRESS, the step's own
  doc and cross-links in one commit with the work; also update the earlier docs a step
  corrects (e.g. the attract-spawn correction should land in `atari_states.md` §2.4 /
  `PORTING_PLAN.md` §2.3).
- **Workflows:** the user ran a step-3 smoke test alternative: avoid long smoke runs —
  run only the changed scenario during development and the full suite at a step gate.
  The user is AFK at times; the lead makes decisions (D-level calls) and records them.
- **Commit/push (user, 2026-12-15):** after every successful task commit and push (`origin`,
  branch `qwen4-test`); still no `git add` of unrelated changes.

## Next steps (stage order)

1. **Step 4b:** collision + scoring model: shot lifecycle, row-band bucket `$1F5A`, the
   `$3095-$309C` latch (consume shot slot), score BCD add `$11D5`, `$305A-$3079` explosion
   records (indexed by shot slot; range left report-only in 4a). Use the model contract
   (`hit_probe` injection) from `tools/spawn_model.py`. Validate on the 11 goldens.
2. **Step 4c:** object movement: playfield rows/HSCROL counters (`$3008-$3015`, LMS
   pointers), `$1277` scroll updates, boat drift, player row (`$300F`), target row
   movement, display list changes (`$051F-$0562`).
3. **Step 4d:** flow/rules/timer/two-player/bonus: `$04C6` modes, START restart, expiry
   decision, `$3087/$3088/$3089`, threshold `$30A6/$30AE/$30AF`, flags `$30A8/$30A9`, best
   score, high-score/title rows, rank row (`$04CE`).
4. **Step 4e:** sound-state model: SFX counters (`$3084/$3085`), POKEY register values from
   stable RAM copies; full live POKEY inventory stays step 6.
5. **Step 5:** asset extraction (screens, both charsets, PMG shapes, colours, sound tables,
   message/rank strings) + G1 additions (1:1 font extraction, 256-px text fit, fine-X/coarse
   tile variants for option A, static palette/attribute fit check).
6. **Step 6:** sound inventory from live play, not attract.
7. **Step 7:** `docs/ATARI_RE_SPEC.md` (verified/hypothesis) + G2 gate (G3 decided).
8. Stage 2: scaffolding/build/tests + first converted title screen ROM (~1 boot ROM);
   Stage 3 display engine; Stage 4 playable core (~first playable ROM); Stage 5 flow;
   Stage 6 sound; Stage 7 polish.

## Open items

- Step 4b-4e models; step 5-7.
- `$3095-$309C` non-zero source [H]; `$3089` writer is single (static scan caveat);
  decision-internal ordering (one VBI) needs breakpoints; ENSIGN (`&7`) cadence never
  exercised live (no in-play OPTION press); `$15E4-$1997` data identity, `$054C-$054F` DL
  overlap, `$2D26`, `$022F`, `$4E/$4F`, `$0222`, target struct, `$1F6A` consumer — §13.
- Option A pre-shifted tile/CHR workload counts (Stage 1/3).
- The `docs/atari_states.md` §2.4 / `PORTING_PLAN.md` §2.3 "targets don't spawn in attract"
  is corrected by the step-3 trace (attract spawns demo targets) — fix the wording.
- Builder notes: no AltirraBridgeServer / Mesen / Gearboy running. `s1-trace-a`,
  `s1-trace-a2`, `s1-trace-b`, `s1-model-spawn` inactive.

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan (original) | `PORTING_PLAN.md` |
| Address map (step 1) | `docs/atari_symbols.md`, `assets/atari/extracted/atari_symbols.json` |
| State captures (step 2) | `docs/atari_states.md`, `tools/atari_states.py`, `tests/data/atari_states.json` |
| Live traces (step 3) | `docs/atari_traces.md`, `tools/atari_trace.py`, `tests/data/atari_trace_*.json` |
| Models (step 4) | `docs/atari_models.md`, `tools/rng_model.py`, `spawn_model.py`, `spawn_validate.py` |
| Stage 0 report | `docs/FEASIBILITY.md` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| Tools list | `tools/README.md` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy process you started. Commit and
push after each successful task (user, 2026-12-15).
