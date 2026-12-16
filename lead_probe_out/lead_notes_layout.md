# Lead notes — 32-column text re-layout (title + HUD) — 2026-12-16

## What the user complained about (BUGS&FEATS "USER PLAYTEST 2026-12-16" #1)
Title/subtitles run off the right edge (not centred); `LEVEL: ADMIRAL` should move;
HUD must be squeezed/reorganised to fit the 32-column NES screen. Fonts are 1:1 by
gate G1 — only the LAYOUT is wrong.

## Ground truth measured by the lead (verified)
- Atari title text lives in mode-2 rows (visible rows, NT row = visible + 1):
  - row 12: SEAWOLF II cols 12-25 (glyphs 12-21), HIGH cols 35-38 (part of
    "HIGH SCORE" continuing on row 13)
  - row 13: LEVEL: cols 2-7, HIGH SCORE (cont.) cols 32-37, SCORE: cols 32-37
  - row 14: ADMIRAL cols 2-8, best-score digits cols 32-37
  - row 15: (C)(P) 1983 EPYX cols 12-28
  - row 17: (C)(P) 1983 BALLY/MIDWAY cols 8-33
- Atari HUD (visible rows 24/25):
  - row 24: [SCORE] cols 4-10, [TIME] cols 18-23, [SCORE] cols 31-37
  - row 25: P0 score 3-10, pips 12-15, timer 19-22, pips 25-28, P1 score 31-38
  (the Atari writes these every VBI: rank $1015-$1021, high score $0FF5-$1006,
  HUD $0FE5-$1006; the status row $0580 etc. — they change at runtime)
- The NES nametable is 32 columns; cols >= 32 are simply not renderable.
- Baked title rows sit on two raster bands: rows 11-15 background $96 (#006EC5),
  rows 16-26 $98 (#2A88E0), text ink $90 (#000E4D). HUD rows 24/25 background
  $96, inverse blocks are the same $90 dark blue (measured pixels).
- Rank word is written EVERY full VBI from $1204 ("ADMIRAL ENSIGN  !!!!") by
  $1015-$1021 -> must be runtime (OPTION toggles ADMIRAL/ENSIGN). High score
  digits written every VBI by $0FF5-$1006 -> must be runtime (best score).
- The bonus message $26C6 ("NEXT BONUS TIME AT " + 4 threshold digits) is a
  single mode-2 row at visible row 19 (NT 20), NOT the current row 19 layout.

## Proposed 32-col layout (lead design; sims in lead_probe_out/layout_title_sim?.png,
## layout_hud_sim.png)
Title (runtime-streamed, 1:1 glyphs):
- row 12 (NT 13): `LEVEL:` cols 0-5 ; `SEAWOLF II` cols 7-16 (justified spacing 1)
- row 13 (NT 14): rank word (8 cells, runtime) cols 0-7 ; `HIGH SCORE` cols 19-28
- row 15 (NT 16): high-score digits (6 cells, runtime) cols 19-24
- row 16 (NT 17): `(C)(P) 1983 EPYX` cols 8-23 (centred)
- row 17 (NT 18): `(C)(P) 1983 BALLY/MIDWAY` cols 1-30 (centred)
HUD (runtime-streamed, 1:1 glyphs, same glyphs as today):
- row 24 (NT 25): [SCORE] cols 0-6 | [TIME] cols 12-17 | [SCORE] cols 25-31
- row 25 (NT 26): P0 score cols 1-6 | P0 pips/RELOAD cols 8-13 | timer cols 14-15 |
  P1 pips/RELOAD cols 20-25 | P1 score cols 26-31
  ([..] = inverse-video block incl. one 0x80 pad cell each side)
Bonus message (NT 20): text cols 0-18, threshold digits cols 19-22.

## Key implementation constraints discovered by the lead
1. `tools/gen_nes_display.py` bakes title/HUD text via `resample()`; the text
   glyphs are from the Atari $2000 mode-2 charset (`CS2`), 1:1 8x8.
   The runtime glyph tiles already exist: `emit_text_glyphs(CS2)`/`gfx_text.c`
   (TEXT_CODES: digits 0x10-0x19, letters 0x21-0x39, 0x80 inverse blank,
   0x90-0x99 inverse digits, 0xA3/0xA5/0xA9/0xAD/0xAF/0xB2/0xB3/0xB4).
   Missing today: `0x27` H, `0x28` G (for "HIGH"), `C` 0x23, `P` 0x30, `/`
   0x0F, etc. — extend TEXT_CODES as needed (they are ASCII-$20 screen codes).
2. The title scene is currently generated WITHOUT `--mask-engine-rows` and
   treated as a static bake. It must be regenerated WITH it (same call style
   as play): the generator masks the runtime cells/rows to the cell fill
   colour and appends the glyph tiles after the scene tiles; the runtime
   `nes_display.c` then sets `hud_gt_base = GD_TITLE_GT_BASE` for the title
   scene and `nes_hud.c` streams the title text when `sw_os[OS_MODE] != 0`.
   (Today nes_hud.c's `hud_update()` returns early in attract and
   begin_scene_upload sets hud_gt_base=0 for title.)
3. Palette rule that matters: engine (runtime text) 16x16 attribute cells
   need palette colour 0 = text background (the cell fill) and colour 1 =
   text ink. HUD labels/digits are inverse video: ink = the sea fill itself
   (the whole 16x16 HUD cell is uniform fill, e1/e2 unused).
   Title cells use the per-row ink: dark $90 on rows 12-15, light $98 on
   rows 17 (and 16 if EPYX is on it); the 16x16 cell spans two rows; rows
   12/13 share the cell row (both dark), 16/17 must both be light or 16
   must stay picture-only if EPYX moves.
   The lead tried several `build_palettes_engine` variants in the generator
   and reverted them (the committed generator is restored); the working
   recipe is:
   - compute the reserved engine palettes FIRST from the engine cells'
     (fill, ink) pairs (build_palettes must not overwrite them),
   - pass them into `build_palettes(..., reserved=[...])` which installs
     them at palette indexes 0..n-1 and runs the PICTURE cover only on the
     remaining slots,
   - engine cell assign = its reserved slot; non-engine cells covered.
   A version that let the picture cover pick first "any palette containing
   fill and ink" gave the title text orange / the HUD text grey boxes
   (rendered proof from the lead's live run — real Mesen screenshot).
4. `nes_hud.c` cell order must mirror the generator's HUD_CELLS list
   (check_text_layout.py in tools/ should verify gen == runtime == design).
5. `src/nes/nes_display.c` build_oam() shows the static ships/sub over the
   play scene (rows 7/9/11 etc. actually render as 4-5 rows then target
   sprites; see the lead's real frame lead_probe_out/nes_play60.png:
   surface boats at 3 rows + 3 target sprites + player boats + a white
   blob; the play scene baked target art overlaps the top rows) — the
   play scene rows 0-4 are baked with target art that conflicts with the
   moving sprites; the lead found the title/play scenes still misplace
   objects (gameplay deep-dive later). DO NOT touch gameplay in this task.
6. Title text colour: the baked title background is per row ($96/$98).
   Keep the palette slots so text = ink and background = fill.

## Handoff to builder (2026-12-16)
- Subagent layout-builder spawned with the layout brief; it owns the generator + nes_hud.c + nes_display.c changes. Lead restores/verifies afterwards.
- Known-good committed state: git HEAD (tools/gen_nes_display.py restored).

