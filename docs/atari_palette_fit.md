# Seawolf II — palette / attribute fit check (Stage 1 step 5, G4 evidence)

> **Superseded for the NES mapping (2026-12-16):** this Stage-1 note used the old
> "common 64-entry NES palette" and did not apply the PPU universal-backdrop rule
> (BG colour index 0 always shows `$3F00`). The generator now uses the measured
> Mesen master palette, an explicit 11-colour GTIA->NES allocation and a PPU-legal
> 4-palette design; see `docs/STAGE3_DISPLAY.md` §12. The Atari colour measurements
> below are unchanged.

Produced by `tools/check_palette_fit.py` → `assets/atari/extracted/palette_fit.json`.
Everything below is measured from the 27 golden screenshots referenced by the
11 traces (states reconstructed from the traces; geometry measured: screen
pixel (x,y) = image pixel (x+8, y+6); image rows 210-223 are bottom border).
Keys: **M** = measured unambiguously, **D** = derived (row-dominant with PF
slots excluded), **A** = measured-approx, **[H]** = unresolved hypothesis.

## 1. Measured Atari colour table

| value | RGB | NES nearest | basis |
|---|---|---|---|
| `$36` | #AD5216 | #18 | M flat-row anchor (rows 0-2, 11 shots, ≥93% single colour) |
| `$38` | #C86D39 | #17 | M flat-row anchor (row 3, ≥91%) |
| `$3A` | #F09365 | #26 | D row-4 dominant non-green (PF slots `$0C/$0E` render green) |
| `$3C` | #FFB68C | #3B | D row-5 dominant non-green |
| `$94` | #00489D | #1C | M flat-row anchor (rows 6-10, ≥90%) |
| `$96` | #006EC5 | #11 | M flat-row anchor (rows 11-16, ≥91%) |
| `$98` | #2A88E0 | #11 | M flat-row anchor (rows 17-24, ≥90%) |
| `$00` | #000E4D | #0C | M mode-2 HUD minority colour (PF1=`$00` text over BK=`$98`) |
| `$0C` | #005F00 | #0B | A green family on rows 3-5; `$0C`/`$0E` not separable from screen data alone |
| `$0E` | #005F00 | #0B | A (same) |
| `$04` | ? | — | **[H]** in screen data (rows 6-24) but not separably visible in the sampled screenshots |
| `$24` | ? | — | **[H]** same |
| `$2A` | ? | — | **[H]** same; note `$2A` is also COLPM0-3 (see §4) |

Median cross-check over all predicted pixels agrees with every anchor above
(`$36/$38/$94/$96/$98` medians equal the anchor RGBs). Unresolved-value
medians (contaminated, hypothesis only): `$04`≈#006EC5, `$24`≈#2A6E9D,
`$2A`≈#005F9D.

Scheduled value never on screen: none of the 11 band values is unused;
`$2E` (the `$02C4` byte) never appears.

**Resolution path for the three [H] values** (not performed here — no new
captures were authorised in this task): one Altirra probe that writes each
value to COLPF0/1/2 and COLPM and screenshots a flat row resolves all three
in ~10 minutes. Recommended before G4 sign-off.

## 2. Bands and per-band colour sets (measured)

Register schedule per docs/FEASIBILITY.md §2 (13 DLI events); row→value sets
measured over 60 screen states (boot image + frame 0 + every 400th frame of
the 11 traces). Bands = maximal runs of rows with identical register sets:

| band (lines) | rows | Atari values | NES (measured subset) |
|---|---|---|---|
| 0-23 | 0-2 | `$36` | #18 |
| 24-31 | 3 | `$0C $0E $38` | #0B #17 |
| 32-39 | 4 | `$0C $0E $3A` | #0B #26 |
| 40-47 | 5 | `$0C $0E $3C` | #0B #3B |
| 48-87 | 6-10 | `$04 $24 $2A $94` | #1C [+3 unresolved] |
| 88-135 | 11-16 | `$04 $24 $2A $96` | #11 [+3 unresolved] |
| 136-167 | 17-20 | `$04 $24 $98` | #11 [+2 unresolved] |
| 168-199 | 21-24 | `$04 $24 $2A $98` | #11 [+3 unresolved] |
| 200-215 | 25-26 | `$98` (+`$00` text, see §3) | #11 |

Distinct NES colours over the whole screen (measured subset): **7** — limit is
13 (4 palettes × 3 + backdrop).

## 3. Attribute cells (16×16 px, NES grid, screen at NES y=8..223)

Cell row c covers display rows {c} for c=0 and {2c−1, 2c} for c≥1; 20 cell
columns. Feasibility question: can 4 BG palettes (3 colours each) + one global
backdrop represent every cell's colour set?

- **Verdict on the measured subset: FEASIBLE** (exhaustive search over
  backdrops + 4-palette cover; no backdrop needed — every cell's set fits some
  palette triple).
- 186 of 280 cells also contain an unresolved value (`$04/$24/$2A`) and are
  **conditional**: they fit iff those three map within the same palette family
  (medians suggest blues/teals, i.e. near `$94`/`$96` — plausible but [H]).
- Known merges/exceptions to accept or mitigate:
  1. `$96` and `$98` both → NES #11: the two blue water bands lose their
     boundary (Atari ΔE between #006EC5 and #2A88E0 is small; visually the
     bands are already close). Option: keep both by assigning one band to a
     sprite palette or accepting the merge (recommended: accept, document).
  2. `$00` (HUD text) → #0C, same NES entry as `$94` (water BK). No cell
     contains both (different screen regions), so no conflict.
  3. `$0C`/`$0E` not separable → both #0B; they never appear in the same cell
     with different required colours, so harmless.
- Cells straddling a DLI band boundary (cell rows containing rows {3,4},
  {5,6}) carry up to 4 measured colours — at the per-cell limit but within it
  (backdrop + 3). No raster-splitting needed, consistent with G0 option A.

## 4. Sprites

- COLPM0-3 = `$2A` on every sampled boundary frame (trace `hw_samples`), set
  once by DLI line 40; never changed during play. One sprite palette colour
  covers all PMG objects → trivially fits the 4 NES sprite palettes.
- Object inventory (measured/extracted): 4 player glyph shapes
  (`$341C/$351C/$3620/$3720`), missiles M0-M3; game shot slots `$3023-$3032`
  = 8 slots × 2 bytes, max 16 nonzero bytes observed (p2_fire/bonus = both
  players) → 8 simultaneous game shots, multiplexed onto the 4 PMG missiles
  [H: multiplexing inferred from 8 slots > 4 missiles; not directly observed].
- **8-sprites-per-line check:** worst case = 4 players + 4 missiles = 8 =
  exactly the NES per-line limit. Fits with **zero margin**: any extra PMG-style
  object on one line (e.g. an explosion drawn as a 9th sprite) would overflow.
  Explosions must therefore be BG tiles or shape swaps within the existing 8
  objects. Targets are screen graphics (mode-4 rows), not sprites — they cost
  CHR, not OAM.
- Note: the 8-game-shot count is above the 4-missile hardware, so on Atari not
  all 8 shots are visible at once; the NES port can legally show up to 8 shot
  sprites if it wants (64-sprite budget), but must then respect the 8/line cap.

## 5. Verdict for G4

Static palette fit: **PASS on the measured subset** (7 distinct NES colours,
all cells ≤ 4 colours, no raster palette writes needed — matches the FEASIBILITY
finding that palettes/CHBASE are static within a mode). Conditional on the
three [H] values resolving into the blue/green family (medians indicate yes).
Sprite fit: PASS at exactly the 8/line limit; design constraint recorded.