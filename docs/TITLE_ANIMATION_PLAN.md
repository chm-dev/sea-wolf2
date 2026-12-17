# Title animation plan — moving rows 6–11 (design / feasibility, 2026-12-16)

Scope: animate the NES title's six moving rows (Atari visible rows 6..11 → NES y 56..103,
NT rows 7..12) to match the Atari Seawolf II title-attract motion. **Design/analysis only** —
no `src/`, `tools/gen_nes_display.py`, `tools/render_scene.py` or status files were changed.
Every claim marked **[V]** is verified by a script listed in §6 and can be re-run by the lead;
**[H]** is a hypothesis or estimate that the implementer must measure.

**Generator state note.** The parallel palette fix landed in `tools/gen_nes_display.py` while this
analysis was running (SHA-256 `57584D4A771940E3…`, 2026-12-16 21:22; fixed 4-palette design
`[21,01,0A,38] [21,01,11,2D] [21,0A,17,3D] [21,0D,07,27]` + per-cell folding). Tile numbers marked
**current** use that version; the earlier pre-palette-fix set (`23C8C44D…`) is kept where it shows
the dependence. Re-run `title_anim_tiles.py` / `title_anim_sprites.py` after the palette engine
stops changing.

## 0. Summary / recommendation

- **Recommended: (b) sprite overlay of the three boats** on a cleaned flat-water background.
  Reason: the six moving rows contain **only boat/wake glyph art over flat water** — no separate
  moving wave/ripple layer exists in the title (`[V]` §1.3). A sprite overlay therefore reproduces
  the entire visible motion with no CHR-budget risk, no active-display NMI nametable writes, and
  it removes the boat colours from the background palettes (protecting the 3-step water gradient).
- **(a) pre-shifted nametable strips** are fully specified as the alternative. **With the current
  palette-fixed generator (room 64 scene tiles) all three measured variants overflow:** `nes8`
  169 new, `nes4` 76 new, `atari5` (5 exact-resample phases at 2 Atari px steps) 91 new (`[V]` §2.1).
  With the pre-palette-fix generator (room 83) `atari5` fitted (69 new, 14 room) and `nes4` fitted
  (54 new, 29 room). Strip feasibility is palette-engine sensitive; if strips are mandated, a
  title-only glyph subset (~25 tiles) makes `nes4` fit (219/232). Runtime for `atari5`: 25–30
  nametable cells per 2-frame phase advance (avg 13.9/frame, peak 30), no CHR writes.
- **Prerequisite decode fix (both designs):** the decoder's HSCROL rule is wrong in sign **and**
  misses a fixed 32 px prefetch for every HSCROL-enabled mode-4 row. Correct rule:
  **visible source window = `8*LMS + 32 − 2*counter` px**. Real Altirra title frame at state 399
  matches this at **15360/15360 px (100.000%)**; today's decoder gets 91.5%, the sign-only fix
  gets 89.7% (`[V]` §2.1). Do **not** regenerate with `−2c` alone: that leaves every HSCROL row
  32 Atari px too far right, and the play scene is affected too even though its counters are 0.
- The Atari directions are not constant: pairs scroll left → right (or right → left) and pause at
  fixed frames (`[V]` §1.2). A first fix can use the opening directions, but a 400-frame gate needs
  the direction/pause timeline table.

## 1. Verified Atari behaviour

### 1.1 Required decoder correction (HSCROL rule)

`[V]` `title_anim_playcheck.py`, `title_anim_allrows.py`; corroborated by the Altirra Hardware
Reference Manual §4.6/4.7 (bit 4 of a mode-line DL instruction enables horizontal scrolling; the
display is pushed right by HSCROL colour clocks and ANTIC fetches extra bytes on the left).

- DL entries for rows 7–12 and 21–24 are `$54/$D4` (**bit 4 = HSCROL enable**). Rows 3–6 are
  `$C4/$84/$04` (no bit 4); the title's patched text rows 13–18 are `$42/$C2` (mode 2, no bit 4).
- With bit 4 set, ANTIC prefetches 4 glyph bytes (mode 4: 4 bytes × 4 colour clocks × 2 physical
  px = **32 px**) before the visible window; HSCROL itself delays the display (content moves right)
  by `counter * 2` px. Therefore for a mode-4 row with bit 4 set:
  `visible source window start S = 8*LMS + 32 − 2*counter` (px, relative to LMS; fetch covers
  **44 bytes** — the current 40-byte clamp in `mode4_pixel` is wrong).
- **Evidence (title):** recorded `shots/recon/atari_trace_title_attract_end.png` vs trace state 399
  (counters per DL row 7..12 = 2,2,3,3,0,0), rows 6..11, 48 scanlines × 320 px at zero shift:

  | decoder rule | matches | % |
  |---|---|---|
  | current `+2c` | 14062/15360 | 91.549 |
  | sign-only fix `−2c` | 13776/15360 | 89.688 |
  | **true `32−2c`** | **15360/15360** | **100.000** |

  Per-row exact-shift check on the same shot: rows 6,7 exact at source offset +28 px (c=2),
  rows 8,9 at +26 (c=3), rows 10,11 at +32 (c=0), rows 20–23 at +32 (c=0); rows 3–5 (no bit 4)
  exact at 0 (`[V]` `title_anim_allrows.py`).
- **Evidence (play):** play_idle state 399 rows 20..23 (counters all 0, same `$54/$D4` entries) match
  the recorded end shot exactly at **+32 px**, 2560/2560 each. So the generated **play** scene's
  HSCROL mode-4 rows (visible rows 6..11 and 20..23) are also 32 Atari px (25.6 NES px) too far
  right today, even though the counters are 0 (`[V]` `title_anim_playcheck.py`).
- **What changes in the generated title after the full fix (f1 counters 1,2,1):** today's decode
  uses `8*LMS + 2c`; the true window is `8*LMS + 32 − 2c`. Rows 6,7 shift **left 28 Atari px**,
  rows 8,9 **left 24**, rows 10,11 **left 28** (= 22.4 / 19.2 / 22.4 NES px); static player rows
  20..23 shift **left 32 Atari px** (25.6 NES px). The lead's "4/4/8/8/4/4 px further right" is the
  sign-only delta; the 32 px prefetch is additional. Regenerate **both** title and play scenes
  from the corrected decode and re-run the title gates.
- Files using the old rule: `tools/analyse_display.py` (`decode_frame`, line 207 + 40-byte strip),
  `tools/atari_dlkit.py` (`mode4_pixel`, `mode2_pixel`), and the old estimate script
  `tools/count_display_variants.py` (`counter*2`). All other checks regenerate through
  `decode_frame`, so they follow it. Mode-2 rows in this game have bit 4 clear and counter 0:
  the mode-2 branch needs no offset change (pass 0).

### 1.2 Exact scroll schedule and phase mapping

`[V]` `title_anim_schedule.py`, `title_anim_runs.py` (400-frame trace and 4400-frame timeout trace).
The visible row is fetched from DL row `(vis+1) % 27`. Each visible row has its own LMS; the two
rows of a pair share one counter `$3008[idx]`:

| visible rows | DL rows | counter | LMS at f1 | S(f1) px | f1 c | direction (opening) |
|---|---|---|---|---|---|---|
| 6, 7 | 7, 8 | `$3008[0]` | 10068, 10116 | 80574, 80958 | 1 | LEFT |
| 8, 9 | 9, 10 | `$3008[1]` | 10153, 10201 | 81252, 81636 | 2 | LEFT |
| 10, 11 | 11, 12 | `$3008[2]` | 10246, 10294 | 81998, 82382 | 1 | RIGHT |

- Counters cycle `2,1,1,0,0,3,3,2…` (rows 6–9) and `1,1,2,2,3,3,0,0…` (rows 10–11): each value
  is held 2 frames; the counter changes on **odd frames for pair 0** (f1, f3, …) and on **even
  frames for pairs 1 and 2** (f2, f4, …). On wrap, LMS moves ±1 byte (rows 6–9: counters decrement,
  LMS +1; rows 10–11: counters increment, LMS −1) — the standard `$1277` helper (`X=$FF`/`$01`).
  `$3008` at f0 = (2,2,1); at f1 = **(1,2,1)**.
- With the corrected rule, `S = 8*LMS + 32 − 2*c` changes by **±2 Atari px every 2 frames**
  (1 Atari px/frame = **0.8 NES px/frame**): no jumps at wraps (e.g. pair 0 f5: LMS 10069, c 3 →
  S(f5)=S(f4)+2). S(f1) is the source phase baked by the regenerated title.
- Average rates: 8 Atari px per 8-frame counter cycle = **6.4 NES px per 8 frames**;
  10 frames = 10 Atari px = **8 NES px = exactly one 8-px NES tile** (this is why the 5-phase
  exact scheme fits a 10-frame cycle, §2.1).
- 400-frame trace direction/pause runs (frame numbers are trace indices; f1 = source):

  | pair | run 1 | pause | run 2 |
  |---|---|---|---|
  | 0 (rows 6–7) | LEFT, move events f1..f115 (58) | — | RIGHT, f117..f399 (142) |
  | 1 (rows 8–9) | LEFT, f2..f204 (102) | f205..f273 | RIGHT, f274..f398 (63) |
  | 2 (rows 10–11) | RIGHT, f2..f158 (79) | f159..f279 | LEFT, f280..f399 (120) |

  A "move event" is a ±2 px S change (one per 2 frames). The opening-direction statement
  ("6–9 LEFT, 10–11 RIGHT") only holds until f115 / f204 / f158. The 4400-frame trace continues
  alternating (~17 LMS ±48-byte double-buffer spawn flips, pauses of 6–438 frames); boat art is
  rewritten 25 times in the moving-row buffers (f1 art survives until f116 for pair 0, f273 pair 1,
  f279 pair 2 in the 400-frame trace).
- **Frame 3555 (4400-frame trace) is the attract re-init, not leaving the title** (`[V]`
  `title_anim_3555.py`): at 3554/3555 counters reset to 0 (pair 1's counter at f3554, all three by
  f3555) and the three pairs' LMS jump back to the template values (10034/10082, 10130/10178,
  10226/10274); rows 13–18 are re-pointed to mode-4 `$54/$D4` for one frame (f3555) and returned
  to mode-2 `$42/$C2` at f3556; the HUD score/ammo bytes `$05AB-$05C4` are cleared. The screen stays the title (no
  page-level change). Pair scroll pauses from f3555 (resumes f3559 pair 2, f3721 pair 0, f4065
  pair 1).
- **No other visible rows move while the title is shown** (`[V]` both traces): only the LMS
  operands of DL rows 7–12 (the six rows above) and counters `$3008[0..2]` change in the 400-frame
  trace; rows 3–6, 19–20, 25–26 are static, rows 13–18 are patched mode-2 text with counter 0 and
  constant LMS, rows 21–24 have counter 0 and constant LMS. Screen-RAM changes on only 3 frames
  (116, 273, 279) and only inside the three moving-row buffers (`$275F-$2795`, `$27BF-$27F5`,
  `$281F-$2855`). The 4400-frame trace adds no other moving art; its f3555 one-frame DL template
  flash for rows 13–18 is the only exception (not visible as motion).

### 1.3 What moves in rows 6–11 at f1 (art content)

`[V]` `title_anim_art.py`, `title_anim_codes.py`, `title_anim_sensitivity.py`,
`title_anim_sprites.py`.

- Flat water bands only: rows 6–9 BK = `$94`, rows 10–11 row 10 scanlines 0–1 BK = `$94`, the rest
  `$96`. No other colours in the water.
- The only non-water pixels are the three **boats with wake glyphs**. At f1 their visible Atari
  screen codes are `07..0D` (upper 8 lines) and `11, 12×5, 13` (lower 8 lines), all normal codes
  (no bit-7/inverse, no PF3/black). Colours: PF1 `$04` grey (316 px per row-pair), PF0 `$24`
  brown (56), PF2 `$2A` gold (8). The **codes `B5-BD` / black do not appear in the title's moving
  rows** — those are play-scene/sub/other glyph families. Over both traces the visible moving-row
  codes are only `01..20` (five boat-drawing families from the spawn system); the background is
  water.
- In the 256-px NES resample the three f1 boats are 45 px wide × 10 px tall (bbox y 50..59, 66..75,
  82..91; 303/303/306 art pixels), at x 46..90, 118..162, 136..180. The "moving water waves" the
  user sees are these wake/stripe glyphs travelling with the boats; **the water itself is static**.
- The 16×16 attribute cells pair the moving rows with their vertical neighbours: image rows 6–7
  share cells with rows 5/8, etc. Across the scroll every cell of a moving band sees all its band's
  art colours: **rows 6–9 need 4 colours**, **rows 10–11 need 5** (two water shades + grey +
  brown + gold; pre-fold NES indices 0x01/0x11, 0x2D, 0x07, 0x27).
- **Palette-fix interaction (`[V]` current generator):** the fixed 4 BG palettes above cannot hold
  the 3 boat colours together with the water in those cells; `quantize_cells` folds per cell —
  e.g. in the corrected title, rows 6 cells fold brown/gold/grey onto 0x0A, rows 8–9 cells fold
  brown/gold onto 0x2D (title `folded_px_total` = 640). So the *static* title's surface-boat
  pixels already lose brown/gold in the background, and a strip animation encoded in the same
  cell palettes inherits that loss. A sprite overlay uses its own 3-colour sprite palette
  `[0x2D grey, 0x07 brown, 0x27 gold]` and keeps all three boat colours, and removes the boat
  colours from the BG cells entirely (measured: cleaning the boats out of rows 6..11 drops the
  corrected scene from 143 to **116** tiles → room 91).

## 2. Mechanism comparison

### 2.1 (a) Pre-shifted nametable strips for the six rows

**Correct generation formula (circular wrap).** For row r let `Art_r[0..319]` be the corrected
f1 visible Atari row (NES colour indices, 0.8-resampled colours), treated as periodic mod 320
(= 40 Atari bytes = one 32-tile NES row). At a cumulative source shift `Δ` (Atari px relative to
f1; + for left-moving content on rows 6–9, − for right on rows 10–11):

```
NES pixel (x, ly) = Art_r[ ( src_x_for_nes(x) + Δ ) mod 320 ],   src_x_for_nes(x) = (5*x+2)//4
```

For NES-pixel-step variants, pre-shift the already-resampled 256-px row circularly:
`row_p[x] = BaseNES[(x + shift_p) mod 256]` (left) / `[(x − shift_p) mod 256]` (right); the
`32 NES columns ↔ 40 Atari columns` mapping stays fixed at the 0.8 resample (tile c covers Atari
source columns ~10c..10c+9; tile boundaries are not Atari glyph boundaries).

The existing play-strip code in `tools/gen_nes_display.py` (`hpx = 2*f`, `sx = min(319,
src_x_for_nes(c*8+lx) + hpx)`, 4 phases, one row) is **not** right for this: the `min(319,…)`
clamp stretches the right edge instead of wrapping (no circular phase); `hpx = 2*f` is the Atari
counter step (1.6 NES px), so 4 phases cover only 0–6 Atari px and never reach the next tile.
Correct: modular wrap (mod 320 Atari px or mod 256 NES px), and at phase wrap **rotate the 32
nametable tile indices by one column** (left-moving rows: screen column c reads the phase table
at `(c + k) mod 32`, k increments when the phase wraps; right-moving rows: `(c − k) mod 32`).
Only 8 NES px (10 Atari px) of shift trigger that rotation.

**Tile counts** (`[V]` `title_anim_tiles.py`; **current** generator functions at hash
`57584D4A…` with the palette fix; f1 corrected decode, 49 glyph tiles from `TEXT_CODES` ⇒
**cap 207 scene tiles**): corrected baseline = **143 scene tiles** (+49 = 192), **room 64**
(today's buggy decode: 146 + 49 = 195, room 61). New distinct CHR tiles (union over all 6 rows ×
all phases, deduped against the base scene and across rows/phases; strip tiles encoded in each
destination cell's palette, missing colours folded to the nearest non-backdrop palette colour):

| scheme (current generator) | phases | new tiles | total scene | room left | NT cells changed per advance (sum/cycle, avg/frame, peak) | verdict |
|---|---|---|---|---|---|---|
| `nes8` (1 NES px) | 8 | 169 | 312/207 | −105 | 224/10 f, 22.4, 30 | **overflow** |
| `nes4` (2 NES px) | 4 | 76 | 219/207 | −12 | 117/10 f, 11.7, 30 | **overflow** (needs −12) |
| `atari5` (2 Atari px, exact resample) | 5 | 91 | 234/207 | −27 | 139/10 f, 13.9, 30 | **overflow** |

Pre-palette-fix generator (`23C8C44D…`, corrected baseline 124, room 83) measured for comparison:
`nes8` 127 new (251/207, −44), `nes4` 54 new (178/207, +29), `atari5` 69 new (193/207, +14) —
i.e. the palette fix's folding (grey 0x2D kept, brown/gold folded per cell) and the 143-tile base
cost the strips their room. **Re-measure after the palette engine is final**; currently strips do
not fit without extra savings (see below).
- Per-row new tiles (current, atari5): 27/8/21/9/22/9 for rows 6..11; per-phase distinct tiles
  30/31/28/30/30 (6 rows each); per-row all-grids 33+14+29+14+29+14 = 133 vs union 121
  (12 placements reused). Tiles with a colour folded into the destination palette: 84 / 68 / 138
  tile instances for atari5 / nes4 / nes8 (brown/gold mostly; the base scene folds them too).
- Colour-class recount (`[V]` `title_anim_sensitivity.py`) is 150/77/93 total grids for
  nes8/nes4/atari5 in 5-colour class space; the count is palette-index independent but the
  *folding* (how many colours the palette engine merges per cell) changes it materially, as the
  two generator versions show.
- **Ways to cut tiles** (already used): global dedupe across rows/phases, uniform-water tiles
  shared with the base scene, only boat-affected tiles new, phase sharing across identical boat
  art, per-phase diff lists. Further: fewer phases (atari5 91 → nes4 76); the 8-phase smooth
  scheme does not fit. A **title-only glyph subset** would free up to ~25 tiles (title HUD needs
  ~24 of the 49 glyphs; needs a per-scene glyph map/base change in `nes_hud.c`): `nes4` then
  fits (219/232, 13 room), `atari5` is borderline (234/232). Alternative: simplify the palette
  folding for the moving bands (fold brown/gold onto grey as the old NES_PAL did) — but that
  changes the approved palette design and the user's title colours. Last resort: switch to the
  sprite overlay (below), which needs **no** strip tiles and leaves room 91 after boat cleanup.
- **Runtime cost:** CHR writes 0 (all preloaded). Only nametable cells whose tile index differs
  from the previous phase need writing: **25–30 cells per phase advance** (out of 192), because
  flat-water cells are unchanged; average 12–22 cells/frame including hold frames. Writing whole
  rows (192 cells) every advance is unnecessary and should be avoided. NMI vblank budget: the
  current active-display NMI does OAM DMA (513 cycles) + up to 6 HUD entries (~180 cycles) + scroll
  restore; 30 cell writes (3 PPU writes each) ≈ 750–1000 cycles `[H]` — total ≈ 1600–1700 of
  ~2273 NTSC vblank cycles, feasible but must be measured. **Do not use the scene-plan
  `up_budget=144` flood during display**: it was sized for PPUMASK=0 scene loads. Queue the cell
  diffs (flat ring like the HUD queue, depth ≥ 32; 30 entries max for the static strips) and drain
  them right after the HUD entries; HUD activity during attract is near zero. Hold-frame animation
  should be idle while `up_active` (scene flood) and reset on scene switch.
- Phase schedules for 0.8 NES px/frame: `atari5` — 5 exact-resample phase images; **1 advance per
  2 frames** (per-pair parity as in §1.2 if desired), each phase held 2 frames; 5 advances =
  10 frames = 8 NES px, rotate indices at the wrap. `nes4` — 4 phases shifted 2 NES px each;
  4 advances per 10 frames (alternate 2- and 3-frame holds, 2 advances per 5 frames), rotate every
  4 advances. `nes8` (rejected) — 1 NES px per advance on 4 of every 5 frames, rotate every 8.
  (When the direction reverses at the §1.2 frames, run the phase sequence backwards and reverse
  the coarse rotation; pauses hold the phase.)

### 2.2 (b) Sprite overlay of the boats

`[V]` `title_anim_sprites.py` (corrected f1, 0.8-resampled NES rows), `title_anim_sensitivity.py`.

- The moving art is three boat clusters; the water is flat, so drawing the boats as OAM sprites
  over a boat-free water background reproduces the whole visible motion. Extract the clusters from
  the corrected f1 256-px rows (art pixels = colour ≠ that scanline's BK): 45×10 px each, 303/303/
  306 px, at x 46..90, 118..162, 136..180, y 50..59 / 66..75 / 82..91.
- **Sprites/OAM:** 8-px columns with art = 7 / 7 / 6 per boat; with 8×8 sprites (the port's
  global sprite size) two 8-row halves → **13 / 13 / 12 = 38 OAM entries** (of 64; would be 19
  with 8×16, but the game's other sprites are 8×8 and sprite size is global). Max sprite columns
  on any scanline = **7** (limit 8; the three boats are on separate row pairs so their loads never
  add). Per-boat distinct 8×8 patterns = 11 / 11 / 9 = **31 distinct pattern tiles** (≤38 if all
  unique); exact-phase variant (5 sampling phases, see below) = **45 distinct non-empty 8×8
  patterns**. Sprite pattern table `$0000` has 15 game tiles used (240 B of 4 KB), so 31–45 more
  is trivial.
- **Palette:** the boats use 3 colours — grey `$04`, brown `$24`, gold `$2A` (approved NES
  0x2D / 0x07 / 0x27). Black/PF3 is never used (no inverse codes), so one of the four NES sprite
  palettes (each: transparent/backdrop + 3 colours) — `[grey, brown, gold]` — covers them
  exactly. With boats removed from the BG, rows 6–11 cells need only the two water colours → no
  conflict with the water gradient.
- **Background cleanup:** replacing the boat pixels in rows 6..11 with the scanline water colour
  reduces the distinct 8×8 colour grids in those rows from 23 to 3 (global-colour count) and, with
  the current palette-fixed generator, the corrected title scene drops from **143 to 116 scene
  tiles** (room 64 → **91**) and folded title pixels from 640 to 386 — the sprite route gets more
  CHR room and removes the boat-colour folds. Re-run `title_anim_tiles.py` after the palette
  engine is final.
- **Motion:** the 0.8 NES px/frame average is realised with integer sprite x by moving each boat
  1 NES px on **4 of every 5 frames** (hold on the 5th): 4 px per 5 frames = 8 px per 10 frames =
  6.4 px per 8-frame Atari counter cycle. Per-pair first-update parity can follow §1.2. Optionally
  reproduce the exact 0.8 resampling by storing 5 sampling-phase pattern sets per boat and moving
  x by `[−2,−1,−2,−1,−2]` per 2-frame step; the simple 1-px schedule differs by at most one
  resampling pixel at art edges. Wrap x modulo the screen width (boats exit and re-enter at the
  other edge; the Atari itself wraps/spawns new boats via the row buffer).
- **Effort/risk vs (a):** much smaller. No CHR budget, no nametable writes during display, no
  NMI asm change, no phase tables/coarse rotation. Changes: extract boat patterns/positions in the
  generator, mask boat art out of the title background, extend sprite CHR/palette upload at boot,
  replace the title's `oam_hide` loop with a small OAM builder + 3 x counters + direction schedule
  table. Risks: the **existing play sprite path is not a safe template** — static inspection:
  `nes_display.c` writes raw OAM `prop = 0x20` (`S_PRIORITY` = behind the opaque BG, palette bits
  0), while `nes_upload.c` uploads `gfx_spr_pal` at `$3F14` (sprite palette 1, not 0). The title
  overlay must use a raw attribute byte with the priority bit clear (front) and matching palette
  slot (`$3F10`+4·pal), and must upload its 3-colour palette there; verify in Mesen. Also hide the
  extra OAM entries (17..37) again when switching title→play (play only rewrites 0..16), and keep
  OAM y-coordinate convention (GBDK y = screen_y − 1). Sprite overlay scales better to later
  boat-type variety than strips (sprite table has room for all boat families).

### 2.3 (c) Simpler options

- `nes4` strip (4 phases × 2 NES px, 2-px steps every 2/3 frames) is the simplest row-scroll
  mechanism; under the current palette-fixed generator it needs 76 new tiles (overflows by 12)
  and would fit only with the ~25-tile title-glyph lever (or the pre-palette-fix engine).
- The chosen sprite overlay is the simplest sufficient mechanism; it needs no timer-driven
  nametable machinery and keeps all three boat colours.
- Not viable: whole-screen `$2005` fine scroll (moves text/HUD too; no raster split in this port),
  per-frame CHR-RAM rewriting of the six rows (6 × 32 × 16 = 3072 B per phase vs the 144 B/vblank
  flood budget, and the tile-pattern explosion stays), per-position tiles (old estimate
  10,524 moving-row tiles for the unconstrained screen).

## 3. Recommended design (b) — exact changes

Prerequisite (land first, separate from this task): apply the full HSCROL decode fix in
`tools/analyse_display.py::decode_frame` (mode-4 HSCROL rows: `hscrol_px = 32 − 2*counter`, read
44 bytes, use live DL bit 4) and `tools/atari_dlkit.py::mode4_pixel`/`mode2_pixel`; regenerate
**title and play** scenes (`title_attract 1 --name title --mask-engine-rows --emit-text`,
`play_idle 1 --name play --mask-engine-rows --emit-text`) and re-check them against real Altirra
frames with `title_anim_playcheck.py`.

1. **Art extraction / background cleanup** — new `tools/gen_nes_title_boats.py` or an option in
   `tools/gen_nes_display.py`: decode f1 with the fixed rule, 0.8-resample rows 6..11, find the
   three non-water clusters, emit (i) `src/nes/gfx_title_boats.c/.h`: 31 distinct 8×8 2bpp sprite
   tiles (or 45 for 5-phase exact), per-sprite `(dx, dy, tile)` descriptors for the 3 boats
   (38 sprites), initial integer x per boat, and the 4-byte sprite palette `[colour0, grey, brown,
   gold]`; (ii) modify the title background input for rows 6..11 to the scanline water colour
   before palette packing (title only). The title scene keeps `--mask-engine-rows --emit-text`.
2. **Boot upload** — `src/nes/nes_upload.c` `s_boot_plan`: append the boat sprite tiles to the
   sprite CHR chunk (or extend `gfx_spr_chr` in `tools/gen_nes_sprites.py` so `GFX_SPR_TILES`
   covers them) and upload the boat sprite palette to the slot selected by the OAM attribute
   (`$3F10` for palette 0); consider also fixing the existing `$3F14`/prop mismatch as a separate
   bug. `nes_nmi.s` unchanged.
3. **Runtime (flat static state, SDCC rules)** — `src/nes/nes_display.c`:
   - file-scope statics: `static uint8_t title_boat_x[3]` (or `uint16_t` for clean wrap),
     `static uint8_t title_anim_tick` (0..4 phase), `static uint8_t title_scene_frame[3]`
     (or one tick + per-boat step counters), direction state; a `static const` schedule table of
     `{scene_frame, dir}` events (from the 400-frame runs if the lead wants the reversals).
   - `game_render()` title branch (replace the `for (i=0;i<17;i++) oam_hide(i)` loop): when
     `up_active` do nothing (HUD handles); else advance x by `dir` on 4 of every 5 ticks, build
     `shadow_OAM[0..37]` from the static descriptor table (`y = 8 + 8*row + dy` using the GBDK
     convention, `tile`, raw `prop = palette` with priority clear, `x = boat_x + dx` clipped/wrapped),
     and hide entries ≥38 (and all 64 once at init / when the title takes over from play);
     `disp_oam_n = 38; oam_dirty = 1;` then `hud_update()`. Use `shadow_OAM` directly as today.
   - No changes to `nes_nmi.s`, `nes_hud.c`, the scene-upload plan, or the tile budget. NMI cost
     stays the existing per-frame OAM DMA (title already triggers it) + HUD.
4. **Direction schedule:** initial directions rows 6–9 LEFT, rows 10–11 RIGHT. For a 400-frame
   gate, add the §1.2 run table as `{frame, dir}` events relative to the title scene start
   (pair 0 swaps at f116/117; pair 1 pauses f205..273 then RIGHT; pair 2 pauses f159..279 then
   LEFT) and hold x during pauses. Boat x wraps at the screen edges.
5. **Fallback if a strip design is chosen instead (a):** with the current palette-fixed generator
   the room is 64 and `atari5` needs 91 new tiles → overflow; pre-palette-fix it fitted (69 new,
   14 room). Cheapest rescue: a title-only glyph map freeing ~25 tiles → `nes4` fits (219/232,
   13 room), `atari5` is 2 tiles over (234/232); otherwise switch to (b) or simplify the moving
   bands' palette folding. Re-run `title_anim_tiles.py` after the palette engine is final and
   re-check the folded-colour cells in rows 6–11 before committing to strips.

## 4. Verification plan (real frames, not RAM)

1. **Preconditions:** decode fix + palette fix + this design built; `./build.ps1` BUILD OK;
   `.map`/ROM size unchanged in shape; run `check_decode_structure.py`, `check_text_ink.py`,
   `check_scene_decode.py`, `port_parity` (as applicable) and regenerate reports; verify the
   corrected decode against the recorded Altirra end shot (expect 15360/15360 rows 6..11, and play
   rows 20..23 exact at +32 px).
2. **Real Mesen frames** (own port/PID, pause, frame stable, step one frame,
   `mesen_take_screenshot`): capture at several title times spanning the schedule — e.g. scene
   frames 1, 15, 31, 61, 91, 116, 130, 160, 205, 280, 310 — covering both direction runs and both
   pauses. For each capture, build the expected Atari reference rows 6..11 from the golden trace
   at the *same scroll phase* (or from the corrected f1 resampled art shifted by the schedule's
   cumulative S minus S(f1), using the 0.8 mapping), crop NES y 56..103, and compare side by side
   + pixel diff. Expected: f1/NES initial matches the corrected f1 art (boats at x 46/118/136 and
   correct background); at +8 NES px per 10 frames the boats move 1 px on 4 of 5 frames; direction
   changes at the §1.2 frames. Allow the documented ±1 NES px sampling-phase difference if using
   one sprite pattern set instead of 5-phase patterns; report the diff numbers and inspect the
   images (the picture is the gate).
3. **Negative control:** perturb the build (e.g., set the animation off, or reverse a direction,
   or use the old +2c decode) and show the gate fails at the frames that should have moved (diff
   increases / side-by-side visibly wrong). Also show the decode-fix gate fails with the old
   decoder (91.5% vs 100%). Record the perturbation and observed failure.
4. **Implementer must measure / check:** OAM entries used (≤64) and actual max sprites/scanline
   (≤8) from `NesSpriteRam` reads; title sprite palette slot and rendered colours via
   `mesen_get_palette`; title frame CPU/NMI timing (no new NMI work for (b)); ROM/bank/map sizes;
   sprite tile count (15 + 31/45 ≤ 256). For (a): unique CHR tiles vs cap 207, per-phase NT cell
   changes, NMI vblank overrun/cycle count, HUD queue behaviour during title, phase/coarse-rotation
   tables byte-compared to the Python model, title scene tile conflicts after palette fix.
5. Evidence to store under `shots/gates/title_anim/` (Atari side, NES side, side-by-side, diff
   numbers, negative-control shot) and reference from the implementation notes.

## 5. Open questions

1. **Direction schedule:** constant opening directions (simple) or the §1.2 400-frame run/pause
   table? Constant directions diverge from the Atari by f116 (pair 0), f159 (pair 2), f205 (pair 1);
   recommend the table for the gate, and confirm with the user.
2. **Decode fix scope:** the +32 px prefetch moves title rows 6–11 and 20–23 as well as **all**
   play-scene HSCROL mode-4 rows (visible 6..17, 20..23) at 0 f1; the lead's brief expected only the
   sign fix (4/4/8/8/4/4 px right). Confirm the full fix is applied before regenerating, and
   re-check the play gate too.
3. **Palette interaction:** with the approved 11-colour palette the row 10–11 cells contain 5
   colours if boats remain in the BG (grey/brown/gold + two water shades); the current palette
   engine folds the title's surface-boat colours (brown/gold, grey in some cells; title
   `folded_px_total` 640) and takes the title to 143 scene tiles, which is what makes the strip
   variants overflow. Confirm the intended fold (the boats' colours) and let the palette agent
   finish before final strip/sprite measurements; the sprite overlay avoids the issue and
   restores the three boat colours with its own sprite palette.
4. **Sprite path hygiene:** confirm in a real Mesen frame whether the existing play sprites are
   visible with raw `prop=0x20` (behind opaque BG) and the palette at `$3F14`; fix/verify the title
   overlay's attribute byte and palette slot independently.
5. **Exact-phase sprites:** use the simple integer-x schedule (31 patterns, ±1 px sampling) or
   5-phase patterns (45 patterns, exact 0.8 resample, x steps −2/−1/−2/−1/−2 per 2 frames)?
6. **Long-term:** at f116+ the Atari spawns new boat art/types (25 row-buffer rewrites, 5 glyph
   families in 4400 frames); first fix keeps the three f1 boats. A later refinement can reuse the
   target/spawn logic and the direction/pause schedule from the model; the sprite table has room.

## 6. Evidence scripts and data (all under `lead_probe_out/`)

| file | verifies |
|---|---|
| `title_anim_schedule.py` / `.json` | per-frame LMS/counter/S for the six rows, DL changes, screen-RAM changes, 400 + 4400 frame traces |
| `title_anim_runs.py` | direction runs and pauses; 4400-frame reset/pause detail |
| `title_anim_3555.py` | attract re-init at f3555 (counters/LMS resets, one-frame mode-4 rows 13–18, HUD clear; stays the title) |
| `title_anim_art.py` / `.json` | moving-row codes, colours, boats; writes `shots/gates/title_anim/atari_title_rows6_11_f1_corrected.png` |
| `title_anim_codes.py` / `.json` | all visible moving-row codes over both traces (`01..20` only; no B5–BD/waves) |
| `title_anim_allrows.py` | exact source offset per visible row vs the title end screenshot (rows 6–11 at 28/26/32, 20–23 at 32) |
| `title_anim_playcheck.py` | zero-shift decoder-rule proof (true 32−2c = 15360/15360; current/flipped fail); play rows 20–23 exact at +32 |
| `title_anim_tiles.py` / `.json` | current generator: corrected baseline 143 / room 64 / cap 207; schemes nes8/nes4/atari5 tile counts (169/76/91 new), NT changes, folds; pre-palette-fix comparison in the doc; boat-cleaned baseline 116 / room 91 |
| `title_anim_sensitivity.py` / `.json` | colour-class counts (palette-index independent), band colour sets (4 vs 5), sprite pattern count |
| `title_anim_sprites.py` / `.json` | boat bboxes, 38 8×8 OAM entries, 31 patterns, 7/scanline, 3-colour palette, background cleanup |

## 7. Implementation status (2026-12-16 evening, before session close)

Design (b) sprite overlay was implemented on top of the lead's corrected decode/palette:

- `tools/gen_nes_display.py`: title-only `extract_title_boats()` / `emit_title_boats()`.
  From the corrected 0.8-resampled title rows 6..11 it extracts the three f1 boats and writes
  `src/nes/gfx_title_boats.{c,h}`: 19 distinct 8x8 2bpp sprite tiles (304 B), 38 sprite
  descriptors (dx,dy,tile; 114 B), palette [0x21,0x2D,0x07,0x27], per-boat x0/y0/artMin/artMax
  (x0 40/112/136, y0 55/71/87, art bbox 6..50 / 6..50 / 0..44).  It then replaces the boat
  pixels of title image rows 48..95 with the scanline water colour before palette packing.
  Play-scene path unchanged.  Title report gains `title_boats`.
- `src/nes/gfx_display_title.h`: `GD_TITLE_CHR_TILES` 173 = **124 scene + 49 glyphs**
  (was 200 = 151 + 49), `GD_TITLE_GT_BASE` 124; report tile_conflicts 0, folded_px_total 192
  (was 440; the surface-boat cells no longer fold).
- `src/nes/nes_upload.c` boot plan: boat sprite CHR appended at PPU $00F0
  (`GFX_SPR_TILES*16`, bank 0) and the 4-byte boat palette at `$3F18` (sprite palette 2).
  Existing `gfx_spr_chr`/`$3F14` uploads untouched.
- `src/nes/nes_display.c`: title branch of `game_render()` builds OAM entries 0..37 (38 sprites,
  entries 38..63 hidden) with raw attribute `0x02` (front priority + sprite palette 2),
  GBDK y = screen_y - 1, x = boat_x + dx, sprite hidden when x < 0 or > 255.  Motion: 1 NES px
  on 4 of every 5 frames = 0.8 NES px/frame.  Static 400-frame schedule table (t = scene frame,
  0 = title_attract f1): boat0 LEFT->RIGHT at t=115; boat1 LEFT->PAUSE at 204 -> RIGHT at 273;
  boat2 RIGHT->PAUSE at 158 -> LEFT at 279; t >= 400 loops.  A run starting while the boat's art
  bbox is fully off-screen re-enters from the leading edge (no wrapping); a boat that exits
  mid-run parks off-screen until the next run.  Animation resets at boot and on every scene
  switch to title.  Play branch hides OAM entries 17..63 (no title-boat leak).  No NMI changes;
  flat static state (title_t, title_tick, title_boat_x[3], title_boat_dir[3], title_started).

**Verified this session:** generator runs (title regenerated); `./build.ps1` BUILD OK (ROM
65,552 B, `_CODE` $C000-$F356 = 13,143 B, free RAM 628 B); `check_decode_structure.py`,
`check_text_ink.py`, `check_scene_decode.py` PASS on the regenerated scenes; real Mesen title
frame after settle (own PID/port 9340, stopped) shows the three boats in rows 6..11 with the
right colours; title palette gate on that frame:
`python tools/check_palette_gate.py --name title --nes shots/gates/title_anim/nes_title_boats_settle.png --atari shots/recon/atari_title_attract.png --out-dir shots/gates/title_anim/palette_title`
-> **PALETTE-GATE title PASS** (10 allocated colours present; boat colours 07/27/2D = 140/597/
3208 px in the frame).

**Not yet verified / remaining work:**
- Real Mesen frames at the scheduled scene times (t = 0/8/16/40/80/116/130/160/205/280/310):
  direction flips, pauses, 0.8 px/frame rate, edge respawn/entry, positions vs the corrected
  Atari reference rows; OAM entry and per-scanline counts; play-leak check after START; negative
  control (animation off / reversed directions).  None of these was run before the wrap-up.
- Only the f1 boat art is used.  The Atari writes new boat glyph families at f116/273/279
  (new boats visible around f130/f290/f320 per the lead); our respawned boat enters immediately
  from the leading edge at the run start - timing difference not yet measured/documented as a gate.
- The 400-frame schedule loops after t=399 (the 4400-frame trace has more runs, not encoded).
- The existing play OAM prop=0x20 / palette-$3F14 mismatch was left untouched (per "do not break
  existing play sprites"); the title boats use their own correct attribute/palette.
- Not play-tested by the user.

### Lead verification + user feedback at session end (2026-12-16 ~22:55)

Lead re-ran on the final ROM (own Mesen 9310, stopped): `./build.ps1` BUILD OK (65,552 B, free
RAM 628 B, SHA-256 3311D041EF590DEE25185E22424F54831B3D6DBF6F6C9A9702B52A3CC1DE83BD);
check_decode_structure / check_text_ink / check_scene_decode PASS; host parity 340/0; palette
gates title+play PASS (`shots/gates/title_anim/nes_title_final.png`, `nes_play_final.png`,
`palette_title/`, `palette_play/`). 10 consecutive real title frames (OAM readback):
boat sprites at OAM y 55/71/87, attribute 0x02 (front, palette 2), hidden entries y=248;
boat x 5/69/179 -> 1/65/183 over 9 frames (4 px in 9 frames = ~0.44 px/frame, NOT the designed
0.8 px/frame = 1 px on 4 of 5 frames - see BUGS&FEATS: possible 30 Hz title loop/capture; NOT
solved). After START the play frame has OAM entries 17..63 hidden (no title-boat leak) and the
palette gate passes.

User feedback on the latest ROM (verbatim issues reported at session end):
- "Left sub looks very good but something happened to the right sub. Its tile is off. This
  needs to be fixed too." (right/gold sub tile/colour issue - see BUGS&FEATS; hypotheses:
  gold 0x27 pixels folded to grey 2D in HUD-engine cells (12,9)/(12,12), or a tile index;
  not fixed.)
- "ships should be moving only in one direction through the screen. Currently they are moving
  back and forth." (replace the L/R reversal/pause schedule with one-way traffic; not fixed.)
- The lead was told NOT to solve these this session; only document them for the next session.
Still not verified by anyone: schedule flip/pause/respawn timing vs the Atari, per-scanline
OAM counts, negative control, user playtest. The Atari writes new boat glyph families at
f116/273/279 (visible ~f130/290/320); the 4400-frame trace has more runs and an attract re-init
at f3555; the current 400-frame schedule only uses the f1 boat art.

## 8. Session 4 finish (2026-12-16 late): right-sub overlay, one-way traffic, 60 Hz loop

This section supersedes the direction schedule in §1.2/§7 and the background-only treatment of
the gold submarine. Root causes were measured; evidence is under `shots/gates/title_finish/`.

### 8.1 Right (gold) submarine — root cause: 4-palette fold, fixed with a sprite overlay

**Evidence (real Mesen frames vs the corrected Atari decode).** The corrected decode
(`title_attract` f1 and `play_idle` f1, 0.8-resampled NES picture) puts the gold submarine at
image rows 176..190, x 154..204, 524 art pixels: gold `0x27` 394, grey `0x2D` 123, brown `0x07` 7
(identical in both scenes). The old generated reports folded exactly those pixels per cell:

| cell | slot (old) | fold |
|---|---|---|
| (11,10) | 0 `[21,01,0A,27]` | 2D→27 x22 |
| (11,11) | 0 | 07→27 x7, 2D→27 x35 |
| (12,9) engine | 3 `[21,0D,07,2D]` | 27→07 x35 |
| (12,10) | 0 | 2D→27 x26 |
| (12,11) | 0 | 2D→27 x31 |
| (12,12) engine | 3 | 27→2D x71 |

Total folds 07:7, 27:106, 2D:114 in BOTH title and play (`title_report.json` /
`play_report.json` before this change). Live frames before the fix, same region
(screen x152..215, y184..199): brown 35 / gold 409 / grey 80 px; after: brown 7 / gold 394 /
grey 123 = exactly the decode. So the tile *pattern/indices* were right; the colours were folded.
It is not a decode bug: the palette space cannot hold the gold sub. The engine slot must keep
`[0D,07,2D]` for the left black sub (its top cells (10,4)/(10,5) are HUD-forced engine cells)
and HUD ink; `[01,0A,27]` is needed by the horizon cells, `[0A,17,3D]` by sky/hills/clouds and
`[01,11,2D]` by the water boundary + title text ink. A gold sub needs a palette with gold AND
grey (and brown) — a fifth triple: no 4-palette design keeps all 10 colours, both subs, the
water gradient and the skyline (checked over the cell colour sets; all required triples:
{01,0A,27}, {0A,17,3D}, {01,11,2D}, {07,27,2D}, {0D,07,2D}).

**Fix.** `tools/gen_nes_display.py`: new `extract_right_sub()` lifts the gold sub out of the
background (to the universal backdrop = light water) for **both** title and play generation and
emits its 14 8x8 tiles + 14 descriptors (x0 152, y0 183, x 154..204) into
`src/nes/gfx_title_boats.{c,h}` (`gd_tsub_*`; tiles appended to `gd_tboat_chr`, so the existing
boot upload length follows: GD_TBOAT_TILES 19→33; `nes_upload.c` untouched). The boats/sub use
sprite palette 2 at `$3F18` = `[21,2D,07,27]`, which has exactly grey/brown/gold; it is uploaded
once by the boot plan and persists into play (the play palette chunk writes only `$3F00-3F0F`).
Both scenes now report `folded_px_total` 0 (title 163 tiles = 114 scene + 49 glyphs; play 109 =
60 + 49). Runtime (`src/nes/nes_display.c`, title block): `title_sub_build_oam()` writes the 14
sprites to OAM entries 38..51 every frame; it is called once after the scene branch in
`game_render` so it draws in play too (play's one-time hide of 17..63 runs before it; entries
17..37 stay hidden, 52..63 were hidden by `title_build_oam`). The play object layer/build_oam was
not changed. Left black sub: background crop unchanged (before vs after real frames: 0/4000
differing pixels in screen x40..139, y160..199 for both title and play).

**Play-frame note.** Live play frames show 17 fewer gold, 4 fewer grey pixels in the region
because the player-boat sprite (OAM #1, y=192 x=160) is drawn in front of the sub (OAM 1 < 38);
the sub pixels themselves match the decode. Play OAM read: #38..#51 = y 183/191, tiles 34..47,
prop 0x02, x 152,160,...,200; sprite palette 2 `$3F18..1B` = 21 2d 07 27 live in play.

### 8.2 One-way ship traffic

The verified Atari title rows (§1.2: HSCROL counters/LMS) scroll visible row-pairs 6-7 and 8-9
**left** and row-pairs 10-11 **right**. The port now moves each f1 boat in that one direction for
ever, with no schedule and no pause:

| boat | rows (y0) | direction | motion |
|---|---|---|---|
| 0 | 6-7 (55) | RIGHT-to-LEFT | x--, wraps to x = 256 - artmin |
| 1 | 8-9 (71) | RIGHT-to-LEFT | x--, wraps to x = 256 - artmin |
| 2 | 10-11 (87) | LEFT-to-RIGHT | x++, wraps to x = -(artmax+1) |

`title_sched_frame/title_sched_dir/title_dir_at` are removed; `title_boat_dir` is a constant
table. Each boat moves 1 NES px on 4 of every 5 frames (0.8 px/frame average, the 0.8x fit of
the Atari's ~1 px/frame). When a boat is fully off-screen it re-enters from its own entry edge
and continues in the same direction. The title animation resets to the f1 positions on every
scene switch to title (existing `title_anim_reset`), keeping the user-approved title design
(single orange sky, gold horizon, right-hill slope, SKYLINE_PATCH) untouched.

### 8.3 Speed: main loop was 30 Hz because the title OAM pass overran the NTSC frame

Measured on the pre-fix ROM (lead_probe_out/title_finish_before.nes, SHA-256 3311D041...):
a persistent Lua endFrame sampler (601 PPU frames) counted `game_frames` 17→317 (+300) while
`sys_time` advanced 600 → the loop ran one game_frame per two displayed frames. Stepping real
PPU frames gave 12 PPU frames → +6 game_frames, boats 18/90/158 → 13/85/163 (5 px in 12 frames
≈ 0.42 px/frame, matching the user/lead's ~0.44-0.5). The OAM x pattern was 0.8 px per *loop
iteration*: at 30 Hz that is 0.4 px per displayed frame. The NMI itself is 60 Hz (`sys_time`).

Mesen profiler on the title loop (cycles/frame): before — `title_build_oam` 25,718 (helper calls
+ `(first+s)*3` multiply, 46 `__mulint` calls/frame), `game_frame` 7,115, `platform_frame`
42,383 total; the loop needed ~35k cycles vs the 29,780-cycle NTSC frame. The first C rewrite
(byte-pointer `shadow_OAM` writes, linear descriptor walk, no multiply) cut `title_build_oam` to
12,413, but stepping still showed 24 game_frames per 32 PPU frames (28.2k average + NMI/vsync
overhead = marginal overruns). Final implementation: `title_build_oam` is hand-written 6502
inline asm in its own function (own scratch `title_oam_s[8]`, no zero-page use; X = OAM byte
offset, Y = descriptor offset; visibility iff the 16-bit x high byte is 0; compile-time assert
GFX_SPR_TILES == 15), giving `title_build_oam` 5,370 cycles/frame and `title_sub_build_oam`
1,962. After: `game_frame` 7,357, `platform_frame` 13,925, NMI ~0.9k → comfortable 60 Hz.

Post-fix measurements (current ROM SHA-256 19342A7D12CEA5B6BC80EB96272E56E708F1E14DFFA8F2A499657FBE3C3BD61D):
- real-time Lua sampler, 602 sampled PPU frames: `game_frames` 25→626 (+601), `sys_time` +601;
- stepped PPU frames (test): +32 game_frames over 32 frames (`tests/nes_title_pixels.mjs`);
- 601-frame run: boat0 wraps=2 moves=255 anomalies=0, boat1 wraps=1 moves=255 anomalies=0,
  boat2 wraps=1 moves=252 anomalies=0, where an anomaly is any step other than 0/-1 or a wrap
  jump for the two left-movers and 0/+1 or a wrap jump for the right-mover; hiddenFrames 2/2/6
  (off-screen parts of the wrap). Ring example (rows mod 256; boat2 216 = x -40):
  `n=125 b2=255 visible; n=126..131 b2 hidden; n=132 b2=216; n=133 b2=217 ...` — it re-enters
  from the left edge and keeps moving right.
- fixed gold sub sprites are static: OAM x=152 y=183, 0 changes over 600 frames.

Old-ROM negative control (same sampler, 601 PPU frames): `game_frames` 17→317 (+300),
boat0 anomalies=158 (the t=115 reversal), boat1 anomalies=31 / hiddenFrames=152 (pause/exit),
boat2 anomalies=29; sub sprite absent (entry 38 hidden: x=0,y=248); right-sub region pixels
brown 35 / gold 409 / grey 80 vs expected 7/394/123.

### 8.4 Verification commands + evidence (`shots/gates/title_finish/`)

- title frame `after_title.png`, play frame `after_play.png`: `node tests/lead_gate_shot.mjs
  <rom> shots/gates/title_finish/after_title.png 2500 9401` / `lead_gate_play.mjs ... 3000
  9401` (own Mesen MCP port 9401; paused, frame stable, stepped one frame, screenshot).
  Old ROM frames: `before_title.png`, `before_play.png`; zooms `zoom_*_subs.png`,
  `zoom_after_play_topleft.png`; side-by-sides `side_by_side_right_sub_{title,play}.png`,
  `title_finish_side_by_side_{title,play}.png`.
- right-sub counts: `python lead_probe_out/tf_verify_sub.py` (decode recomputed by the
  generator pipeline; region screen x152..215 y184..199). Before/after and left-sub diff
  in §8.1 above.
- `node tests/nes_title_pixels.mjs` (MESEN_MCP_URL=...:9401): **TITLE-PIXELS PASS**, 21/21
  checks (added: gold sub OAM 38..51, background region plain water, composed right-sub
  colours == Atari decode 7/394/123, 60 Hz stepped frame check, one-way motion with wrap check,
  play sub OAM present + title entries 17..37 hidden). Output `nes_title_pixels_output.txt`.
- palette gates: `python tools/check_palette_gate.py --name title --nes
  shots/gates/title_finish/after_title.png --atari shots/recon/atari_title_attract.png
  --out-dir shots/gates/title_finish/palette_title` → PALETTE-GATE title PASS; same with
  `--name play ... after_play.png ... atari_play_idle.png` → PASS (all 10 colours present).
- `python tools/check_decode_structure.py` → STRUCTURE PASS; `check_text_ink.py` → TEXT-INK
  CHECK: PASS; `check_scene_decode.py` → CHECK PASS (generated scenes unchanged by the
  sprite lift except the sub cells; decode checks all green).
- motion logs: `motion_after.txt` (602-frame run), `motion_after_wrap_window.txt` (wrap ring),
  `motion_old.txt` (old-ROM negative control), `play_oam_check.txt` (play OAM/palette read).
- generator: title `python tools/gen_nes_display.py title_attract 1 --name title
  --mask-engine-rows --emit-text`; play `python tools/gen_nes_display.py play_idle 1 --name
  play --mask-engine-rows`. `./build.ps1` → BUILD OK, ROM 65,552 B, free RAM 616 B.

### 8.5 Residuals / notes

- Still only the f1 boat art; the Atari spawns new boat glyph families at f116/273/279 (visible
  ~f130/290/320) and re-inits the attract at f3555 — not implemented; the three boats now wrap
  forever in their one direction.
- HUD update frames remain expensive (~15.7k cycles per `hud_update` call in the profiler;
  frames with a HUD update peaked ~33.9k in `platform_frame`): on the title this only happens
  after scene switches / HUD state changes (gameplay-fix's `hud_update_maybe` gating), so steady
  attract is 60 Hz but those transient frames can still drop one. Not title-animation code.
- Play frames have live play-object sprites drawn in front of the gold sub (player boat OAM 1,
  targets etc.), so the region's pixel count differs from the decode by the occluded pixels.
- The Lua ring stores x mod 256 (216 = -40); `vis` bits 1/2/4 = boat0/1/2 visible.
