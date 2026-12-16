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
2. decodes it with the validated display model (`tools/atari_dlkit.py` +
   `tools/analyse_display.py`): per-row LMS pointers and HSCROL counters from
   `docs/display_model_state.json`, mode-4 rows through the `$3800` charset
   (screen byte = glyph index, bit 7 = inverse; glyph = 8 scanlines of
   4 logical px × 2 bit), mode-2 rows through `$2000`, GTIA values from the
   13-event DLI band schedule;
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
capture of the same frame): title_attract f1 = **77.0%** exact pixels
(53,240/69,120). The residual is the fine HSCROL sub-pixel step, the three
unresolved GTIA values and capture quantisation — not a layout error.

## 6. G4 items / compromises (options + visible effect)

1. **Three unresolved GTIA values ($04/$24/$2A).** Documented medians used
   (`docs/atari_palette_fit.md`): $04≈#006EC5, $24≈#2A6E9D, $2A≈#005F9D.
   Effect: water/sky hues in bands that contain them may be slightly off; a
   one-shot Altirra COLPF/COLPM probe would settle it (still open).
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
