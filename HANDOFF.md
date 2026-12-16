# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 · **Branch:** working tree only (Stages 2-4 tasks leave changes
uncommitted for the lead) · **Phase: Stage 4 complete** (playable core: input D14-provisional,
ported spawn/collision/scoring/timer/flow from the validated models, sprite object layer, host
parity + Mesen gameplay tests green). **ROM built, NOT play-tested** — checklist in
`docs/STAGE4_GAMEPLAY.md` §7. Gate G2 (input map) still open; G3 decided; G0 = option A.

## Current state

- **Stage 1-3 (done):** models, spec, display engine — see `docs/ATARI_RE_SPEC.md`,
  `docs/STAGE2_BUILD.md`, `docs/STAGE3_DISPLAY.md`.
- **Stage 4 (done, 2026-12-16, working tree):** shared logic in `src/game*.c`, `src/objects.c`,
  `src/rng.c` mirroring `$3000-$30B2`/`$04C0-$04CF` byte-for-byte (D3); VBI-order frame loop;
  software collision latch (row-band proxy; record path deferred — BUGS&FEATS.md); sprite object
  layer from `tools/gen_nes_sprites.py`; scene bank-split (`-Wf-bo1` + `SWITCH_ROM(1)`, PRG 64 KiB,
  verified in Mesen); host parity vs the Python models (`tools/port_parity.py`: 340 frames,
  0 mismatch); `tests/nes_gameplay.mjs` 21/21 PASS; `tests/nes_display.mjs` 11/11 still PASS.
  Details + real outputs: `docs/STAGE4_GAMEPLAY.md`.
- **Budgets:** ROM 65,552 B (PRG 65,536); `_CODE` C000-DE47; free internal RAM 898 B;
  ~11k cycles/frame of work vs ~25k free (Mesen profiler, dense window).
- **Gates:** G0 option A; G1 0.8×/1:1 text; G3 decided; **G2 open** (D14 map implemented as
  provisional: pad0 A/START/SELECT/B, pad1 A/arrows = player 1).

## Next steps (stage order)

1. **User playtest** of `roms/seawolf2.nes` with the §7 checklist; feed bugs to `BUGS&FEATS.md`.
2. **Stage 5 flow:** HUD digit/message rows drawn from state, attract UX, record/splash rendering
   once the latch geometry is recovered, 1:1 text reflow.
3. **Stage 6 sound** from the 4e state flags; **Stage 7 polish**.

## Open items

- Record-path latch geometry (GTIA playfield-pixel overlap) unresolved — rows in
  `BUGS&FEATS.md`; Stage 4 scans with hits only.
- Stage 3/4 display limits (dark HUD rows on the regenerated play scene, sprite-proxy targets,
  8-sprite/line worst case): `docs/STAGE4_GAMEPLAY.md` §6.
- `docs/atari_states.md` §2.4 "targets don't spawn in attract" still wrong (trace-proven).
- Builder notes: MesenCE-MCP was started/stopped by the Stage 4 task; no AltirraBridgeServer
  or Gearboy running.

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan (original) | `PORTING_PLAN.md` |
| Stage 4 gameplay architecture + playtest checklist | `docs/STAGE4_GAMEPLAY.md` |
| Stage 3 display engine + budgets | `docs/STAGE3_DISPLAY.md`, `tests/nes_display.mjs` |
| Stage 2 build/pipeline/smoke | `docs/STAGE2_BUILD.md`, `build.ps1`, `tests/nes_smoke.mjs` |
| Atari spec / models / traces | `docs/ATARI_RE_SPEC.md`, `docs/atari_models.md`, `docs/atari_traces.md` |
| Address map (step 1) | `docs/atari_symbols.md`, `assets/atari/extracted/atari_symbols.json` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| Tools list | `tools/README.md` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy process you started.