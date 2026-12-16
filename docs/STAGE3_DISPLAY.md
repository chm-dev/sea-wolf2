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
