# Seawolf II — text/fonts 1:1 extraction and 256-px fit (Stage 1 step 5)

Basis: `assets/atari/extracted/font_glyph_sheet.png`, `font_ascii_map.json`,
`charset_mode2.bin/.png`, `screens/boot_rows.json`, `screens/live_text_rows.json`
(all produced by `tools/extract_atari_assets.py`, verification PASS in
`assets/atari/extracted/manifest.json`). Every statement below is either
measured from those artifacts or marked [H].

## 1. The font

- Mode-2 text uses CHBASE `$20` → glyph base `$2000`, 8 bytes/glyph.
  Only codes `$00-$7F` are addressable inside the captured window
  (`$2000-$23FF`, 1024 B = 128 glyphs); code bit 7 is the **inverse** flag,
  not a second glyph bank — confirmed by the HUD rendering "SCORE"/"TIME" as
  inverse characters (codes `$B3 $A3 $AF $B2 $A5` = inverse of `S C O R E`).
- Mode-4 graphics use CHBASE `$38` → `$3800-$3BFF`, also 1024 B captured;
  high bytes on mode-4 rows are inverse flags too (verified: 91 892 bytes
  ≥ `$80` over the sampled states, all resolving to glyphs `$00-$7F`).
- `font_ascii_map.json` maps every glyph to an ASCII character with a
  per-glyph basis: `verified` (proven by an on-screen string rendered through
  a known ASCII−0x20 path: rank row `$1015`, message row `$10E8`, results
  labels `$11A8`, BCD nibble|`$10` at `$1358`), `visual` (decoded by reading
  the extracted bitmap; no on-screen instance observed), or graphics/special.
  Screen code = ASCII − 0x20 for the verified set.

## 2. Which rows carry text (measured)

Display rows (27 total): 0-2 blank, 3-18 mode-4, 19-20 mode-2, 21-24 mode-4,
25-26 mode-2. Mode-2 rows are the text rows:

| row | LMS (measured) | content (measured decode) |
|---|---|---|
| 19 | `$2696` | title block letters: graphics codes `$C0-$CF` (inverse glyphs `$40-$4F`), runs of 9+4 and 9+5 glyphs on two character lines; boot image also carries small-font lines (codes `$07-$0D`, `$11-$13`, `$01-$08`) |
| 20 | `$26BE` | same block-letter pattern (second title line pair) |
| 25 | `$0580` (disp buffer, not `$2500` RAM) | inverse labels: ` SCORE ` (cols 4-10), ` TIME ` (19-23), ` SCORE ` (32-38) on char line 0; line 1 carries underscore bars (`$90` runs), `!!!!` ammo marks (`$01`×4) and `$99` boxes |
| 26 | `$05A8` (chained: DL opcode `$02` = mode-2, no explicit LMS, continues row 25's pointer +40) | first character lines inside the traced window are blank; the remaining columns fall past `$05FF` and were **not captured** [open item]. The score digits seen in screenshots live beyond the window; Stage 3 should re-capture with a wider disp region or derive them from the `$0580` buffer model |

Notes:
- The title block letters are **graphics glyphs** (`$40-$4F`, inverse): they
  must be ported as tile art from `charset_mode2.bin`, not as font text.
  16 glyphs, 8×8 each — cheap to bake into CHR.
- The HUD lives in a `$0500`-window buffer (`$0580+`), i.e. it is rewritten by
  the game per frame (score digits, ammo marks, RELOAD label scan `$11A8`).
  Digits themselves were not captured in the traced window [open item, same
  as row 26].
- Message/bonus rows use the same block-letter mechanism (measured: the
  bonus scenario's rows 19/20 carry the same `$C0-$CF` runs as the title).

## 3. 1:1 fit into 256 px

NES screen 256 px ÷ 8 px glyph = **32 text columns** vs Atari's 40.
G1 decision: fonts/text are ported 1:1 and re-fitted (no horizontal resample).

Measured column usage per text row (from the decodes above):

| row | used columns (Atari 0-39) | fits 32? | reflow option |
|---|---|---|---|
| 19/20 block letters | runs at cols 12-20 and 25-28 (max single run 9) | yes (centered: 32−9)/2 ≈ col 11 | none needed; keep runs, re-center |
| 25 labels | cols 4-10, 19-23, 32-38 + marks 12-15, 26-29 | **no** (spans 4-38 = 35 cols) | split: keep ` SCORE `/` TIME ` (cols 4-23) on row 25, move the second ` SCORE ` (high-score label) to row 26; or shorten to `SCR` |
| 26 | unmeasured [open] | unknown | decide after re-capture |
| message rows | block runs ≤ 13 cols | yes | re-center only |

Proposed layout (option, not decision): row 25 = ` SCORE nnnnnn  TIME nn`
(≈ 20 cols), row 26 = `HIGH SCORE nnnnnn` + ammo marks; both ≤ 32 cols.
Block-letter title lines are re-centered (≤ 13 cols each).

## 4. Glyph inventory for CHR

- Font: 128 glyphs × 8 B = 1 KiB of pattern data; only the glyphs actually
  used (verified set + block letters + digits) need CHR tiles — measured used
  set: digits `0-9`, `A-Z` (verified subset), space, `!`, `(`, `)`, `/`, `:`,
  block letters `$40-$4F`. Budget: ≤ 60 tiles of 8×8 = well within budget.
- Inverse rendering: NES has no per-character inverse; bake inverse glyphs as
  separate tiles (pattern inverted at extraction time) — `[H]` implementation
  note for Stage 3.

## 5. Open items

1. Row 26 digits / HUD digit glyphs not captured (disp window ends at `$05FF`;
   row 26 LMS `$05A8` runs past it) — re-capture with a wider window needed.
2. Block-letter glyph shapes verified to exist (`$40-$4F`) but the title's
   exact letter→glyph assignment was not decoded to letters; visual match
   against `charset_mode2.png` is enough for porting.
3. `font_ascii_map.json` `visual`-basis glyphs (lowercase run, some caps) have
   no on-screen instance in the goldens; they only matter if Stage 3 adds text.