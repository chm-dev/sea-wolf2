# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (mode-4 glyph decode + live DL row modes) ·
**Branch:** working tree only (Stages 2-7 tasks leave changes uncommitted for the lead) ·
**Phase: Stage 7 (polish, regression, handover) complete + three post-handoff render fixes;
NES port awaiting the user's playtest.**

## Current state

- **Stages 1-7 done + display-model correction.** ROM `roms/seawolf2.nes` (65,552 B;
  PRG 65,536; mapper 30, CHR-RAM, vertical, no battery) — **built, NOT play-tested**.
  The generator/display model now decodes ANTIC mode 4 as a glyph mode: screen
  code -> `$3800` charset -> four MSB-first 2-bit pixels, BK/PF0/PF1/PF2, bit-7
  inverse `3-ci`, HSCROL `2*counter`; row mode comes from the live DL bytes (title
  rows 13-18 are mode 2). `$04` now renders as the capture's dark title/HUD text.
  Guards: `check_scene_decode.py` + new `check_decode_structure.py`; title 75.85% /
  play 79.12% pixel match, but the side-by-side visibly contains hills, boats, sub,
  SEAWOLF II, copyright lines and HUD. Scenes regenerated: title 256 tiles/4,096 B;
  play 208+48 glyphs/4,096 B. Mesen 9109: title-pixels 14/14, display 13/13,
  flow 18/18, sound 14/14, smoke 5/5, parity 340/0; gameplay repeats 20/21 with
  the known seven-edge fire-timing flake. Details `docs/STAGE7_REPORT.md` §13;
  `docs/STAGE3_DISPLAY.md` §10. RAM free 658 B; `_CODE` C000-EC5E.

## Open items

- **User playtest** `roms/seawolf2.nes` with `docs/PLAYTEST.md`; confirm the title/play
  pictures in the user's own Mesen/FCEUX. This host's native screenshots stay a uniform
  field — the PPU-readback renders (`build/diag/ppu_render_*.png`) are the visual evidence.
- Gate G2 (input map incl. controller-2 live confirmation) — user-only.
- Palette: 3 unresolved source colours (`$04/$24/$2A`), conditional fit *[H]* — one
  Altirra probe closes it (`docs/atari_palette_fit.md` §1).
- Record/splash latch geometry unresolved (`BUGS&FEATS.md`; goldens contradictory).
- Gameplay fire-edges flake (§ above): re-run first; only chase if it stops varying.

## Next steps

1. **User playtest** (checklist `docs/PLAYTEST.md`); feed results into `BUGS&FEATS.md`.
2. If the playtest confirms the pictures: NES phase complete → start `GB_PORT_PLAN.md`
   (PORTING_PLAN §4 Stage 7 exit rule).