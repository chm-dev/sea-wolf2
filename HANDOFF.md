# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (title-fidelity pass: mode-2 text decode, band/compare
fixes, per-row picture palettes) ·
**Branch:** working tree only (Stages 2-7 tasks leave changes uncommitted for the lead) ·
**Phase: Stage 7 (polish, regression, handover) complete; display fidelity markedly
improved; NES port awaiting the user's playtest.**

## Current state

- **Stages 1-7 done + two display-fidelity passes.** ROM `roms/seawolf2.nes`
  (65,552 B; PRG 65,536; mapper 30, CHR-RAM, vertical, no battery) — **built, NOT
  play-tested**. The title now decodes the Atari picture cleanly: `SEAWOLF II`,
  LEVEL/ADMIRAL, HIGH SCORE, both `(C)(P)` lines, HUD text, hills with caps,
  sea bands. Exact-pixel match vs the recon capture: title 80.97% / play 84.52%
  (was 75.85/79.12). Guards: `check_decode_structure.py`, new
  `check_text_ink.py`, `check_scene_decode.py`. Scenes regenerated: title
  120 tiles/1,920 B; play 147 tiles + 48 glyphs/2,352 B. Fresh Mesen 9110:
  title-pixels 14/14 (live PPU == generated), display 13/13, flow 18/18,
  sound 14/14, smoke 5/5, parity 340/0; gameplay 20/21 with the known
  seven-edge fire-timing flake. Details `docs/STAGE3_DISPLAY.md` §11 and
  `docs/STAGE7_REPORT.md` §14. RAM free 658 B.

## Open items

- **User playtest** `roms/seawolf2.nes` with `docs/PLAYTEST.md`; confirm the
  title/play pictures in the user's own Mesen/FCEUX. This host's native
  screenshots stay unusable — the PPU-readback renders
  (`build/diag/ppu_render_*.png`) are the visual evidence.
- Known picture deviation: surface boats / submarines / sky clouds appear on
  the Atari but not in the decoded NES picture (outside the mode-2/4 rows the
  display model covers; not classic PMG players in the title frame either).
- Gate G2 (input map incl. controller-2 live confirmation) — user-only.
- Palette: 3 unresolved source colours (`$04/$24/$2A`), conditional fit *[H]* —
  one Altirra probe closes it (`docs/atari_palette_fit.md` §1).
- Record/splash latch geometry unresolved (`BUGS&FEATS.md`; goldens contradictory).
- Gameplay fire-edges flake: re-run first; only chase if it stops varying.

## Next steps

1. **User playtest** (checklist `docs/PLAYTEST.md`); feed results into `BUGS&FEATS.md`.
2. If the playtest confirms the pictures: NES phase complete → start `GB_PORT_PLAN.md`
   (PORTING_PLAN §4 Stage 7 exit rule).