# Stage 3 — display engine

Status: **complete 2026-12-16** (working tree; not committed by this task).
The ROM is built and the display test passes, but it is **not play-tested** —
there is no gameplay yet (Stage 4). This stage renders a *state*; it does not
simulate one.

Deliverables: `tools/gen_nes_display.py` (golden state → NES scene data),
`src/nes/nes_display.{c,h}` (uploader / dirty-tile streamer / shadow-OAM),
generated `src/nes/gfx_display_{title,play}.{c,h}`, `tests/nes_display.mjs`,
and this document.

## 1. Pipeline

`tools/gen_nes_display.py <scenario> <frame> --name <n>`:

1. reconstructs one frame of `tests/data/atari_trace_<scenario>.json`
   (screen RAM `$2500-$2FFF`, display window `$0500-$05FF`, `$3000` block);
2. decodes it with the corrected display model (`tools/atari_dlkit.py` +
   `tools/analyse_display.py` - the generator delegates to
   `analyse_display.decode_frame` itself, see §9-§10): per-row LMS pointers
   and row modes come from the frame's live display-list bytes, while
   HSCROL indices/counters come from `docs/display_model_state.json` and
   shift by two physical pixels per counter. Mode 4 is a glyph mode: screen
   code bits 6:0 select an eight-byte `$3800` glyph; each glyph byte holds
   four MSB-first 2-bit indices (0=BK, 1=PF0, 2=PF1, 3=PF2), each logical
   pixel drawn two physical pixels wide; bit 7 reverses the colour index
   (`3-ci`). Mode 2 keeps its existing one-bit screen-code decode. GTIA
   values come from the 13-event DLI band schedule;
3. resamples to the NES window: **picture rows 0.8× horizontal**
   (`x_atari = (5·x_nes+2)/4`, gate G1), **text rows 1:1** fitted into 32
   columns (Atari cols 32-39 dropped — see §6);
4. packs colours into ≤4 BG palettes by a greedy set-cover over the distinct
   16×16 attribute-cell colour sets (`docs/atari_palette_fit.md` method);
5. builds a deduplicated tile cache → CHR bytes, 32×30 nametable, 15×16
   attribute cells (palette index replicated over the four 8×8 quadrants),
   16 palette bytes, and the shadow-OAM table for the PMG set;
6. emits `src/nes/gfx_display_<n>.{c,h}` + `build/stage3/<n>_report.json`.

`src/nes/nes_display.c` uploads a scene with the display off
(`set_bkg_data` / `set_bkg_tiles` / `set_bkg_attributes_nes16x16` /
`set_bkg_palette`), loads shadow OAM (GBDK DMA-copies it each vblank), and
exposes `disp_set_tile()` + a 16-tiles-per-frame `disp_flush()` streamer for
dirty updates. `disp_scene` (0 title / 1 play) is toggled by the Start button
so the test can drive it without writing RAM.

## 2. Measured budgets (this build)

| item | title | play | budget |
|---|---|---|---|
| unique CHR tiles | 254 | 255 | 256 / nametable index space |
| CHR bytes uploaded | 4,064 | 4,080 | 8,192 (8 KiB CHR-RAM) |
| nametable | 960 B | 960 B | 960 B |
| attribute cells | 240 B | 240 B | 240 B |
| distinct NES colours | 7 | 7 | 13 (4×3 + backdrop) |
| palette merges / tile conflicts | 0 / 0 | 0 / 0 | — |
| OAM entries used | 4 | 6 | 64 (8 / scanline) |

ROM/build (`build.ps1`, clean run): ROM 32,784 B (PRG 32,768); `_CODE
C000-F3C0` (13,249 B); `_DATA $0300+$21`, `_BSS $0315+$154`; **free internal
RAM 1,105 B of 2,048**. CPU: no raster kernel (gate G0 option A); steady-state
per-frame cost is one `joypad()` read + a branch, so the measured no-kernel
budget (~25.0-25.3k free cycles/frame, `docs/FEASIBILITY.md` §4) is untouched;
scene changes cost one full VRAM upload (display off).

## 3. Moving-row scroll (gate G0 option A) — decision and measurement

The measured workload (`assets/atari/extracted/display_variants.json`) is
**10,524 distinct moving tiles** across all observed states against a
**512-tile / 8 KiB** CHR budget, and a *nametable* can only index **256**
tiles. Per-position pre-shifted CHR for the eight HSCROL row-pairs is therefore
infeasible, and even one row's four fine variants (4 × 32 = 128 tiles) do not
fit beside a ~255-tile scene. The generator emits the pre-shifted strip only
when it fits (`GD_<n>_SCROLL_VARIANTS`; 0 for both shipped scenes).

Chosen mechanism: **dirty-tile streaming** (`disp_set_tile` / `disp_flush`,
≤16 tiles/frame) plus, where a row fits, pre-shifted strips. This is the
"pre-shifted into tiles/CHR and updated as dirty tiles" wording of the G0
decision, sized to what actually fits. Stage 4 drives the streamer from the
game state; the fine sub-tile scroll (1.6 NES px steps) is quantised to the
coarse tile grid — a documented G1/G4 compromise, not a kernel.

## 4. OAM / PMG mapping

Per `docs/atari_models.md` 4b/4c and `docs/atari_palette_fit.md` §4: slots 0-3
→ missiles M0-M3, slots 4-7 → players P0-P3; the four player glyphs sit on the
two boat rows (gameplay rows 21/23), shots rise from the firing row. The
generated table is `gfx_<n>_oam` (y, tile, prop, x per `OAM_item_t`). Worst
case 4 players + 4 missiles = 8/line = the NES limit, zero margin; the test
asserts ≤8/line on the generated table (measured max 2 for the golden frame).

## 5. Test output (real, 2026-12-16)

`node tests/nes_display.mjs 40` against MesenCE-MCP (started and stopped by
this task):

```
PASS  frame loop advances (game_frames)  @0x300: 0 -> 32 over 40
PASS  vblank counter advances (sys_time $22)  $22: 0 -> 38
PASS  frame pacing ~1:1  delta 32 vs 40
PASS  title nametable == gd_title_map  960 bytes
PASS  title CHR tile count <= 256  disp_tiles=254
PASS  play nametable == gd_play_map  960 bytes
PASS  OAM table entries parse  6 entries
PASS  4 player glyphs on the two boat rows  4/4
PASS  sprite-per-line <= 8  max 2 on a line
info: hardware OAM matches 18/24 bytes of the generated table
PASS  title screenshot 256x240
PASS  play screenshot 256x240
DISPLAY PASS
```

Screenshots: `shots/stage3/nes_title.png`, `shots/stage3/nes_play.png`;
comparisons `shots/stage3/cmp_title_atari_vs_nes.png`,
`cmp_play_dec_vs_nes.png`, `cmp_play_atari_vs_nes.png`.

Reference check (`tools/compare_display.py`, decoded frame vs the Altirra
capture): after the §10 mode-4 correction, title_attract f1 = **75.85%**
exact pixels and play_idle f0 = **79.12%**. The earlier 77%/80.5% figures
were not evidence of a correct picture: flat water/sky bands inflate the
score while mode-4 rows were index noise. The visual gate is now structural
(`tools/check_decode_structure.py`) plus side-by-side inspection of the
decoded hills, boats, SEAWOLF II text and HUD.

## 6. G4 items / compromises (options + visible effect)

1. **GTIA values `$24`/`$2A` remain approximate.** The title capture settles
   `$04` as dark-blue text (rendered as `$00` = #000E4D in the scene CMAP);
   `$24`≈#2A6E9D and `$2A`≈#005F9D are still documented medians
   (`docs/atari_palette_fit.md`). A one-shot Altirra COLPF probe would close
   the remaining two.
2. **Text rows drop Atari columns 32-39.** G1 requires 1:1 text in 256 px but
   the Atari HUD spans 40 columns; the second ` SCORE ` label (cols 32-38) and
   part of the ammo marks are not rendered. Effect: the right-hand HUD label is
   missing on the title/play HUD. Full reflow (the `docs/atari_text_fit.md` §3
   proposal) is Stage 5 work.
3. **Fine scroll quantised to the tile grid** (§3). Effect: moving rows step in
   whole-tile increments instead of 1.6-px steps.
4. **Palette merges:** none needed for these two frames (7 colours ≤ 13), but
   frames with >4 colours in one 16×16 cell would merge; the generator reports
   `attr_merges`/`tile_conflicts` (0 here).

## 7. Known limits

- **Hardware OAM readback:** the 4 player entries match the generated table;
  the shot entries (slots 4-5) read back as 0 in this Mesen build (18/24 bytes
  match). Generated + shadow-side tables are verified; on-hardware sprite
  position for shots is *not* confirmed — flagged, not claimed.
- **Mesen does not expose CHR bytes** (`NesChrRam` reads 0), so the pattern
  table is verified by nametable equality + screenshots, not byte compare.
- The decoded picture is a *faithful pipeline* result, not pixel-identical to
  the Atari (see §5 77%); the 0.8× resample + 4-palette limit lose detail.
- No gameplay, input mapping (G2), sound or flow — Stages 4-6.
---

Lead verification (2026-12-16): the lead rebuilt from the working tree (`build.ps1`: BUILD
OK, ROM 32,784 B, free RAM 1,105 B, no warnings) and re-ran `node tests/nes_display.mjs
40` on a fresh Mesen (started and stopped by the lead): 11/11 checks, DISPLAY PASS (frame
loop, vblank, pacing 40/40, title/play nametables == generated maps 960 B each, CHR tiles
254 <= 256, OAM 6 entries, 4 player glyphs on the boat rows, max 2 sprites/line, 256x240
screenshots). Stage 2 `gfx_title.{c,h}` archived under `archive/stage2_gfx/`. Accepted
with the documented G4 items (per-position pre-shifted CHR infeasible -> dirty-tile
streaming, fine scroll quantised to the tile grid, 3 provisional GTIA values, text cols
32-39 dropped until the Stage 5 reflow, hardware shot-slot OAM not confirmed).

## 8. Scene generator fix (2026-12-16, post-handoff render bug #3)

The generated scene data rendered as noise (see `docs/STAGE7_REPORT.md` §10). Three
generator-side defects were fixed in `tools/gen_nes_display.py`; the upload path and the
PPU were not at fault:

1. **Palette table.** The generator's hardcoded `NES_PAL` was a shuffled hand-typed copy
   of the NES master palette, so GTIA->NES colour mapping (and every `$3F00` byte) was
   wrong. Now the canonical table (same as `tools/render_scene.py`).
2. **Attribute model.** Per-cell 4-palette assignment is kept, but the cell grid is now
   packed into the *hardware* 64-byte attribute table (8x8 bytes of 32x32-px blocks,
   four 2-bit fields per 16x16 quadrant, `br<<6|bl<<4|tr<<2|tl` - nesdev wiki "PPU
   attribute tables") and emitted as `gd_<scene>_attr[64]`, uploaded per scene at
   `$23C0` from bank 1. The old uniform captured table (`gfx_attr_hw.c`, deleted) made
   every tile decode through palette 1 regardless of how it was encoded - the noise.
   The 16-byte palette table is uploaded to `$3F00` (slot 0 + backdrop included);
   previously only `$3F04+` was written.
3. **Tile budget.** Tile dedup keys on the encoded 64-entry local-index grid (identical
   bytes are interchangeable across cells because rendering goes through each cell's
   attribute palette). Overflow beyond the cap snaps rare grids to their nearest kept
   neighbour (reported as `snapped_tiles`; 0 for both shipped scenes). HUD glyph tiles
   are appended after the scene tiles for masked (play) scenes only: `GD_PLAY_GT_BASE`
   marks their index; the runtime uses `hud_gt_base` (nes_hud.c) instead of the old
   fixed `GT_BASE` 200. The attract scene streams no text: no glyph tiles, and the
   engine-row mask is not applied (the title keeps its own HUD-row art); for play the
   mask is cell-aligned to the HUD-owned cells and each owned cell gets a dedicated
   `[fill, fg, e1, e2]` palette so the cell's other 8-row half stays readable.

Measured after the fix: title 214 tiles / 3,424 CHR bytes, play 202 + 48 glyphs /
4,000 bytes; `tools/render_scene.py` shows both scenes correctly; live PPU readback
equals the generated tables (`tests/nes_title_pixels.mjs`, 14/14).
(Superseded by §9: the decode fix changed the tile counts to 256 / 208+48.)

## 9. Decode unification (superseded in part by §10)

The generator's `decode_atari` was made a thin wrapper over
`analyse_display.decode_frame`, and `tools/check_scene_decode.py` now guards
that equivalence byte-for-byte for both shipped scenarios. That removed a
real generator/model divergence, but the unified model was still wrong: it
treated each mode-4 screen byte as four raw colour indices and used the
static row table's mode for every frame. The resulting 77%/80.5% scores were
false positives caused mainly by flat sky/water agreement.

The latent HUD bugs exposed by that regeneration (shadow sentinel vs tile
255; `disp_tiles` uint8 truncation) remain fixed as recorded in
`docs/STAGE7_REPORT.md` §11.1.

## 10. Corrected mode-4 glyph decode (2026-12-16)

`atari_dlkit.mode4_pixel` now performs the actual ANTIC mode-4 fetch: low
seven screen-code bits select a glyph in the static `$3800` charset; each of
its eight bytes supplies four MSB-first, 2-bit colour indices; each logical
pixel is two physical pixels. Index 0/1/2/3 map to BK/PF0/PF1/PF2, and screen
bit 7 applies the lead-verified reversed-colour rule `ci = 3 - ci`. HSCROL
still shifts by `2 * counter` physical pixels.

Two related corrections were required for the golden title to decode:

* row mode comes from the frame's live `$0500` display-list bytes. The title
  page-flip patches rows 13-18 to mode 2, where their `$2E66...` screen codes
  are mode-2 text; the static row table remains the source of HSCROL indices;
* `$04` is rendered as the dark-blue text colour measured in the capture
  (`#000E4D`). The previous provisional `$04≈#006EC5` made the otherwise
  correct mode-2 title text invisible against the `$96` water.

Evidence: title f1 75.85% / play f0 79.12% exact-pixel matches; the side-by-
side now contains the hill band, `SEAWOLF II`, both `(C)(P)` lines, LEVEL/HIGH
SCORE and the bottom HUD (the surface boats/sub/clouds were claimed here but
are *not* decoded — see §11 deviations). `tools/check_decode_structure.py`
checks the structural landmarks independently of the percentage. Regenerated
scenes use 256 tiles / 4,096 CHR bytes each (title: 256 snapped-grid tiles;
play: 208 scene tiles plus 48 HUD glyphs); the live PPU re-render matches the
generated render in `tests/nes_title_pixels.mjs`.

## 11. Title-fidelity pass (2026-12-16, sub-agent *fix-fidelity*)

Four coupled defects kept the title round from matching the live Atari capture
(`shots/recon/atari_title_attract.png`; capture geometry verified shift 0
against the decode, `tools/compare_display.py`):

1. **Mode-2 rows stored one code line per display row.** The game puts the 40
   character codes of a text row at its LMS and every one of the 8 scanlines
   re-reads that same line (glyphs from the `$2000` charset, bit 7 leftmost,
   code bit 7 inverts, on→PF1). The old decoder walked 8 different code lines
   per row, producing the "sparse marks"-like double-struck text. Verified
   against an Altirra render of the same memory (`variant A` bit-exact).
2. **Band schedule was wrong.** `BAND_EVENTS` in `tools/analyse_display.py`
   now encodes the measured schedule (screen rows: ≤17 `$36`, 18-25 `$38`,
   26-31 `$3A`, 32-45 `$3C`, 46-83 `$94`, 84-130 `$96`, ≥131 `$98`; PF events
   at 48/131/168/200). The previous guess shifted every colour boundary.
3. **`compare_display.active_crop` mis-aligned the comparison** (it padded 8
   rows and pasted the capture at y+8); fixed to a direct crop, which removed
   a systematic 8-row offset from all earlier percentages.
4. **Mode-4 picture colours are per-row calibrated.** The glyph geometry
   (2bpp MSB-first from `$3800`, bit-7 inverse `3-ci`) is confirmed, but the
   four values of a row do not map through the plain BK/PF0/PF1/PF2
   registers: e.g. row 4 value 0 is the hill *green*, row 3 value 2 is the
   cloud grey. `analyse_display.M4PAL` (rows 3-12, 21-24) carries the
   measured per-row value→GTIA table; new CMAP entries cover the measured
   extras (cloud/cap grey `#CDC6D2`, sun `#FFEA8F`, hull greys/browns).

Results: title f1 **80.97%** / play f0 **84.52%** exact-pixel match (was
75.85/79.12). New guard `tools/check_text_ink.py` asserts letter-like ink
runs on the text rows (and that the row-17 separator stays blank);
`check_decode_structure.py` still passes.

Regenerated scenes: title 120 tiles / 1,920 CHR bytes; play 147 scene tiles +
48 HUD glyphs / 2,352 bytes. The palette packer gained a best-fit fallback
(when more distinct 2-colour attribute cells exist than the 4 hardware
palettes, the closest palette wins and the remainder folds to slot 0;
play: 19 merges / 34 folded grids). Rebuild OK (ROM 65,552 B, free RAM
658 B). Fresh Mesen (port 9110): smoke 5/5, display 13/13, title-pixels 14/14
(live PPU readback == generated render), flow 18/18, sound 14/14, host parity
340/0; gameplay 20/21 with the pre-existing fire-edge timing flake (7 rising
edges vs ≥8; game logic untouched by this pass).

**Remaining deviations (documented, not fixed):** the surface boats,
submarines and sky clouds appear in the Atari capture but not in the decoded
picture — they live outside the mode-2/4 screen rows the row model covers
(live `a.pmg()` reads hpos `$00`/size `$00` on the title, so they are not
classic PMG players either); the NES scene therefore shows hills/sea/text/
HUD without them. Native Mesen screenshots remain unusable on this host;
the PPU-readback renders (`build/diag/ppu_render_*.png`) are the evidence.

## 12. Palette / universal-backdrop fix (2026-12-16, palette-fix task)

Supersedes the greedy set-cover description in §1 item 4 and the palette
tables / expected colours in §8-§11. Scope: `tools/gen_nes_display.py`, the
independent renderers, both generated scenes; no gameplay/runtime source
change (the 16-byte scene palette still uploads byte-identically through
`gd_*_pal`).

### Root cause
NES PPU rule: a BG cell's colour index 0 ALWAYS displays the universal
backdrop `$3F00`, whatever the drawing palette's own entry 0 holds. The old
generator put per-cell colours at entry 0 of every palette, and
`tools/render_scene.py` read `pram[p*4+ci]` for ci=0, so the static render
looked right while the real Mesen title lost the flat sky band and the hills
(they rendered as backdrop sea) and the water gradient collapsed (0x96/0x98
both NES 0x11). The old GTIA->NES table was the FCEUX-ish "common 64-entry"
palette, not Mesen's.

### Measured palette + approved allocation
`MESEN_PAL` is the 64-entry Mesen default master palette measured with
`mesen_get_palette` after writing 0x00..0x3F to palette RAM (2026-12-16);
the same table is in `tools/render_scene.py`, `tools/check_palette_fit.py`,
`tools/lead_offline_render.py`, `tools/ppu_composite.mjs` and
`tests/nes_title_pixels.mjs`. Explicit GTIA->NES mapping (`GTIA_TO_NES`,
user-approved 2026-12-16 20:55, sky collapsed to one orange):

| GTIA | meaning | NES | Mesen RGB |
|---|---|---|---|
| 0x94 / 0x96 / 0x98 | water dark / mid / light | 0x01 / 0x11 / 0x21 | (0,42,136) / (21,95,217) / (100,176,255) |
| 0x36 / 0x38 / 0x3A / 0x3C | sky (all four bands) | 0x17 | (153,78,0) |
| 0xC4 | hills | 0x0A | (0,82,0) |
| 0x2E | sun | 0x38 | (228,229,148) |
| 0x0C | clouds / snow caps | 0x3D | (184,184,184) |
| 0x2A | gold | 0x27 | (234,158,34) |
| 0x04 | grey / title text ink | 0x2D | (173,173,173) |
| 0x24 | brown trim | 0x07 | (86,29,0) (kept distinct) |
| 0x00 | black / HUD ink | 0x0D | (0,0,0) |

Other GTIA values fall back to the nearest entry in `MESEN_PAL`. This is
**11 distinct NES colours including the backdrop** (10 non-backdrop). The
initial proposal kept four sky bands and merged brown into 0x17 (13 distinct
colours); the user approved collapsing the sky to a single orange so the water
triple and grey/brown/black keep distinct slots.

### Four palettes (PPU-legal)
Every palette is `[backdrop 0x21, c1, c2, c3]`; entry 0 is the universal
backdrop, so a cell may use only the backdrop + 3 non-backdrop colours.
Slots 0-2 are picture palettes, slot 3 is the HUD engine palette:

- slot 0 `[21, 01, 0A, 38]` - water / hills / sun
- slot 1 `[21, 01, 11, 2D]` - water boundary + title-text ink
- slot 2 `[21, 0A, 17, 3D]` - hills / sky / cloud caps
- slot 3 `[21, 0D, 07, 27]` - engine = `[backdrop, ink 0x0D, e1=0x07 brown, e2=0x27 gold]`

HUD row fill = 0x21 (masked HUD cells flattened to the backdrop; the engine
palette's entry 0 is the fill, entry 1 the streamed glyph ink 0x0D). Title
engine palette + 3 picture palettes = 4 total; the engine palette is reserved
for HUD-owned cells on both scenes. Why these triples: 12 non-backdrop slots
for 10 colours leaves 2 duplicates, while the cell layout needs 0x2D with 0x11
(title text), 0x01 with 0x11 (water boundary), 0x01 with 0x0A (hills over
water), and 0x0A with 0x17/0x3D (sky/hills/cloud caps). A 13-colour
allocation (0x2D in both the engine and text palettes plus all four sky
colours) needs 13 non-backdrop slots and does not fit. The design was chosen
by an exact search over engine triples x three picture triples (fold cost =
recoloured pixels; a picture cell may use a palette only if it keeps >=25% of
the cell and one of its dominant colours). Engine `[21,0D,07,27]` beat
`[21,0D,2D,27]` because it avoids duplicating 0x2D; the search picked the same
design for title and play.

### Folding (in-cell only)
`quantize_cells()` (rewritten; the old global >4-colour fold is gone) assigns
each 16x16 cell and folds only colours outside the assigned palette, inside
that cell: recoloured to the nearest kept non-backdrop colour (CIELAB; never
the backdrop, never globally). Play's pre-shifted scroll strips fold the same
way into the destination cell's palette (`scroll_folded_pixels`). Residual
folds (complete list in `build/stage3/*_report.json`):

- title: folded_pixels 07:131 17:140 27:21 2D:343 38:5 (total 640 px), 24 cells
- play: 07:60 17:140 27:6 2D:241 38:5 (total 452 px), 22 cells; scroll strips 2D:268

All 11 colours remain displayed. Visible trade-offs: grey 0x2D folds inside
HUD-adjacent sub/boat cells assigned the engine palette (0x2D stays in the
title text and sub cells assigned slot 1); brown/gold trim folds in the surface
boat cells over water/hills (e.g. cells (3,4..6), (4,9), (4,10); the boats keep
their grey hulls); the few 0x17 sky corner pixels in cells (3,0), (3,7), (3,8)
and (3,15) fold into hills/cream; 5 sun pixels in cells (2,7), (2,8) fold.
Hills, cloud caps, sun, the three water blues, sky, title text and all HUD
colours are preserved (0x0A folded = 0).

### New expected values (real Mesen frame; bands unaffected by animation shift)
Title and play real frames (256x240, scene at y=8), modal RGB per row:
y 8-41 `#994E00` (0x17 sky); y 42-52 modal `#005200` (hills 0x0A; sun 0x38
`#E4E594` at y 48-52, cloud caps 0x3D `#B8B8B8` at y 33-39, sky 0x17 still
534 px in 42-52); y 53-89 `#002A88` (0x01 dark water); y 90-137 `#155FD9`
(0x11 mid water); y 138-199 `#64B0FF` (0x21 light water / backdrop), aggregate
y 138-223 modal `#64B0FF`. HUD streamed rows y 200-215 have black modal at
207 and 215 (text). All 11 colours are present; title text ink 0x2D 3027 px.
Report values: both scenes `distinct_nes_colours=11`, `backdrop=33`,
`attr_merges=0`, `tile_conflicts=0`, `palette_fallbacks=0`,
`fold_fallbacks=0`, palettes `[[33,1,10,56],[33,1,17,45],[33,10,23,61],
[33,13,7,39]]`. Title: unique_tiles 195, gt_base 146, CHR 3120 B,
scroll_variants 0. Play: unique_tiles 115, gt_base 66, CHR 1840 B,
scroll_variants 4. (Counts from the pre-decode-fix title f1 / play f1 frames;
a later HSCROL-window decode fix shifts rows horizontally, not the palette
design.)

### Evidence + reproduction
All under `shots/gates/title_palette/` (git-ignored): `nes_title.png`,
`nes_play.png` (real Mesen frames via `tests/lead_gate_shot.mjs` 2500 9320 /
`tests/lead_gate_play.mjs` 2000 9320 on our own Mesen, port 9320, stopped
afterwards), `title_side_by_side.png`, `play_side_by_side.png` (Atari crop
x8..327 | NES active 256x216), `bands_title.json`, `bands_play.json` (per-row
modal RGB + checks + palette-normalised label-match diff stats: title 83.61%,
play 89.75% - diagnostic only), `ppu_readback.json` (live `NesPpuMemory`:
`$3F00=0x21` and `$3F04/08/0C=0x21`; BG palette 16/16 =
`21 01 0a 38 21 01 11 2d 21 0a 17 3d 21 0d 07 27`; attributes 64/64; CHR
3120 B; nametable 887/960 outside the streamed HUD rows 20/25/26; frame
stable at 151), `old_render_title.png`/`old_render_play.png` (pre-fix
renderer/tables), `new_render_title.png`/`new_render_play.png` (fixed
renderer), and `negative_control.txt`.

Negative control: pre-fix real frame `shots/remediation/gate_title_v9.png`
modal bands: y0-25 `#155FD9` sea (0x36 sky band missing), y26-33 `#994E00`,
y34-41 `#FE8170`, y42-52 `#155FD9` sea (green hills missing), y53-89
`#007C8D` (0x1C teal) and y90+ `#155FD9` (0x96/0x98 merged at 0x11). Old
render_scene bands on the old tables: y0-25 `#AC7C00`, y26-33 `#E45C10`,
y34-41 `#F87858`, y42-47 `#005800`, y48-52 `#0078F8`, y53-89 `#008888`,
y90+ `#0078F8`; new render: y8-41 `#994E00`, y42-52 `#005200`, y53-89
`#002A88`, y90-137 `#155FD9`, y138+ `#64B0FF`.

Re-run:
`node tests/lead_palette_readback.mjs <abs rom> <abs ppu_readback.json> 2500 9320`;
`python tools/check_palette_gate.py --name title --nes <png> --atari shots/recon/atari_title_attract.png`;
`python tools/check_palette_gate.py --name play --nes <png> --atari shots/recon/atari_play_idle.png`.
Checks re-run green: check_decode_structure (STRUCTURE PASS), check_text_ink
(TEXT-INK CHECK: PASS), check_scene_decode (CHECK PASS), check_palette_fit
(FEASIBLE; `palette_fit.json` regenerated with the measured Mesen table),
`tests/host_gameplay.ps1` (340 frames, 0 mismatching, HOST PARITY PASS),
`./build.ps1` BUILD OK (ROM 65,552 B, free RAM 664 B), and
`node tests/nes_title_pixels.mjs` (TITLE-PIXELS PASS: live PPU palette /
attribute / nametable / CHR == generated; live render == generated render).

### Title attract boat sprites (2026-12-16 evening, before session close)

- Title background rows 6..11 (image rows 48..95) now bake flat water only; the three f1 boats
  are extracted by `tools/gen_nes_display.py` into `src/nes/gfx_title_boats.{c,h}` (19 8x8 sprite
  tiles, 38 sprites, palette [0x21,0x2D,0x07,0x27]) and animated as OAM entries 0..37 in
  `src/nes/nes_display.c` (raw attribute 0x02 = front + sprite palette 2 at $3F18; boot plan
  uploads the tiles at sprite PPU $00F0, bank 0).  Motion: 1 NES px on 4 of every 5 frames;
  schedule per 400-frame period: boat0 LEFT->RIGHT at t=115, boat1 LEFT->PAUSE at 204->RIGHT at
  273, boat2 RIGHT->PAUSE at 158->LEFT at 279 (t = scene frame, 0 = title_attract f1).  Play
  branch hides OAM 17..63.  Title scene report: `GD_TITLE_CHR_TILES` 173 = 124 scene + 49
  glyphs, `GD_TITLE_GT_BASE` 124, tile_conflicts 0, folded_px_total 192.
- Real-frame evidence: `shots/gates/title_anim/nes_title_boats_settle.png` (three boats visible);
  `python tools/check_palette_gate.py --name title ...` -> PALETTE-GATE title PASS.
  Motion schedule / OAM / play-leak / negative control remain to be verified (see
  `docs/TITLE_ANIMATION_PLAN.md` section 7).

## 13. Session 3 (2026-12-16 evening): HSCROL decode fix, user skyline edit, 10-colour re-allocation, title boat sprites

Supersedes §12 where they conflict (11 colours / 0x38 / the §12 palette tables and expected
values). Authoritative state at session end:

- **HSCROL decode** (see `docs/ATARI_RE_SPEC.md` §3.3): mode-4 DL bit-4 rows (`$54/$D4`, rows
  7-12/21-24) show source window `8*LMS + 32 - 2*counter` px, 44-byte fetch. Verified live:
  title rows 6-11 15360/15360 px, play rows 20-23 10240/10240 vs the real Altirra end shots.
  `tools/analyse_display.py`, `tools/atari_dlkit.py::mode4_pixel/mode2_pixel`,
  `tools/count_display_variants.py`. Both scenes regenerated; this moved rows 6-11 and 20-23
  by 25.6 NES px (the old play scene was wrong there too). Decode checks now pass on the fixed
  decoder; `compare_display.py` title frame 1 vs the phase-unknown capture is diagnostic only.
- **User skyline edit** (their marked-up NES reference image, 2026-12-16): flat orange sky (one
  colour), **gold horizon band** (`0x27`) in place of the old yellow/sun band, rightmost hill
  sloping down to the water mirroring the left side. Encoded as `SKYLINE_PATCH` in
  `tools/gen_nes_display.py` (149 px in active rows 36..44; 124 sky->gold, 20 hill-slope swaps,
  5 sun->sky), applied to BOTH scenes (their background rows 0..44 are identical). The Atari
  sun GTIA 0x2E now maps to NES 0x27; NES 0x38 yellow is no longer used. Intentional
  differences from the Atari: single sky colour, full-width gold horizon band, hill slope.
  The title real frame equals the user's image in rows 32-49 (`nes_title_final.png`).
- **Colours + palettes** (10 NES colours incl. backdrop; 9 non-backdrop): backdrop 0x21,
  water 0x01/0x11/0x21, sky 0x17 (0x36/0x38/0x3A/0x3C), hills 0x0A (0xC4), horizon+sun+gold
  0x27 (0x2E/0x2A), clouds 0x3D (0x0C), grey 0x2D (0x04), brown 0x07 (0x24), black 0x0D
  (0x00, shared HUD ink). Re-derived on the corrected art: slots 0-2 `[21,01,0A,27]`
  `[21,01,11,2D]` `[21,0A,17,3D]`, slot 3 engine `[21,0D,07,2D]`. The horizon cells (row band
  y 40-55) hold exactly {01,0A,27}, the sky/hills cells {0A,17,3D}; all 9 colours are kept.
  `quantize_cells` now folds engine cells whose picture half holds none of the engine triple's
  colours to the nearest engine colour (cell (12,9) gold -> 2D), so `palette_fallbacks=0`.
  Reports: title/play distinct_nes_colours 10, backdrop 33, attr_merges 0, tile_conflicts 0,
  palette_fallbacks 0, folded_px_total 227 (folds 07:7, 27:106, 2D:114: semi-transmitted gold
  boat pixels/HUD cells; 2D folded in text/boat cells). Title unique_tiles 173 = 124 scene +
  49 glyphs (gt_base 124), CHR 2768 B; play 119 = 70+49 (gt_base 70), CHR 1904 B, 4 scroll
  variants. Title scene report includes `title_boats` (19 tiles, 38 sprites, palette
  [33,45,7,39], x0 40/112/136, y0 55/71/87, art 6..50/6..50/0..44).
- **Title boat sprites**: see the "Title attract boat sprites" note in §12 and
  `docs/TITLE_ANIMATION_PLAN.md` §7. Boot plan uploads 304 B of boat CHR at sprite PPU $00F0
  and the 4-byte palette at $3F18 (sprite palette 2); OAM 0..37 raw attr 0x02 (front, palette 2),
  GBDK y = screen y - 1; play hides OAM 17..63. 400-frame direction schedule; 0.8 px/frame
  intended (1 px on 4 of 5).
- **Verification at session end** (real Mesen, own PIDs stopped): BUILD OK 65,552 B, free RAM
  628 B, SHA-256 3311D041...; check_decode_structure/check_text_ink/check_scene_decode PASS;
  host parity 340/0; palette gates title+play PASS on the final frames
  (`shots/gates/title_anim/nes_title_final.png`, `nes_play_final.png`,
  `shots/gates/title_anim/palette_title/`, `palette_play/`); lead OAM check: title boats y
  55/71/87 props 0x02, x 5/69/179 -> 1/65/183 over 9 frames, play OAM 17..63 y=248.
- **Open (user-reported at session end; see BUGS&FEATS + HANDOFF, do not assume fixed):** right
  (gold) sub tile off; title ships must move only one way through the screen (currently
  reverse/pause/re-enter); title animation moved only ~0.44-0.5 px/frame in the lead capture
  (possible 30 Hz title loop); play sprite prop 0x20 vs palette $3F14 suspicion. Gameplay and
  sound rewrites are the next session's main tasks.
