# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 · **Branch:** working tree only (Stages 2-5 tasks leave changes
uncommitted for the lead) · **Phase: Stage 5 flow complete on the state side; NES HUD text
rows blocked by a toolchain defect** (below). **ROM built, NOT play-tested** — checklists in
`docs/STAGE4_GAMEPLAY.md` §7 and `docs/STAGE5_FLOW.md` §5. Gate G2 (input map) still open.

## Current state

- **Stages 1-4 (done):** see `docs/ATARI_RE_SPEC.md`, `docs/STAGE2_BUILD.md`,
  `docs/STAGE3_DISPLAY.md`, `docs/STAGE4_GAMEPLAY.md`.
- **Stage 5 (2026-12-16, working tree):** flow rules ported and tested — mode machine,
  SELECT/OPTION edges, START enter/re-init, timer expiry -> attract + best copy, bonus
  message latch, rank/high-score/message layouts specified against `$11DF/$11E5/$11F1/
  $1204/$1214`. `tests/nes_flow.mjs` FLOW PASS (8 PASS + 6 SKIP, skips = the HUD-row defect).
  Gameplay 21/21, display 11/11, host parity 340 frames / 0 mismatch, all re-run on the
  final ROM. Details + probe matrix: `docs/STAGE5_FLOW.md`.
- **Blocker (new, `BUGS&FEATS.md`):** on-screen HUD text rows cannot be written reliably —
  GBDK's VRAM transfer buffer lives in the stack half-page (`$0100-$01FF`), burst+small
  queue mixes corrupt, and raw PPUDATA writes never land in this Mesen build
  (`tests/chrprobe/` probes C/C4/C5/D/E). Stage-5 streaming uploader reverted; stage-4
  display path kept. Scenes render; HUD rows stay dark.
- **Budgets:** ROM 65,552 B (PRG 65,536); free internal RAM 897 B; scenes 200 tiles each +
  glyph tiles 200-247 (`src/nes/gfx_text.{c,h}`, regenerate with
  `python tools/gen_nes_display.py --emit-text`).

## Next steps (stage order)

1. **User playtest** of `roms/seawolf2.nes` (checklists above); feed bugs to `BUGS&FEATS.md`.
2. **Fix the VRAM write path** (own NMI transfer from `$0200+` scratch, or bank-0 tables +
   full-nametable bursts per HUD change) so the stage-5 HUD rows can be re-enabled — the
   engine/layout tables and `nes_flow.mjs` skips are ready for it.
3. **Stage 6 sound** from the 4e state flags.

## Open items

- Record-path latch geometry unresolved; residual documented in `BUGS&FEATS.md` (no rule
  guessed — goldens contradictory).
- Stage 3/4 display limits: `docs/STAGE3_DISPLAY.md` §6, `docs/STAGE4_GAMEPLAY.md` §6.
- **Stage 5 fix direction:** HUD text rows do not render because GBDK's VRAM buffer is the lower stack (\-\); fix = own NMI PPUDATA path + flood-fill upload, see `docs/STAGE5_FIX_NOTES.md` (next step, before Stage 6/7).
