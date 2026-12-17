# Title boat/wake art families (NES polish, 2026-12-17)

User bug after the accepted NES phase: **"Water is not animated as on ATARI."**
The title's six moving rows (Atari visible rows 6-11, three scrolling row-pairs)
contain only flat water plus **boat/wake glyph art**; there is no separate
moving-water pattern (`docs/TITLE_ANIMATION_PLAN.md` §1.3). The missing
animation is the Atari's periodic rewrite of the boat/wake glyph art inside
each scrolling strip. The port had only the f1 art (family A).

## Atari ground truth (*verified*)

Source: `tests/data/atari_trace_attract_timeout.json` (4400 frames),
`lead_probe_out/title_anim_schedule.json` (screen-RAM diff events), decoded
with `tools/analyse_display.py`. Each row-pair's 7-cell top+bottom block in
the strip (`$275F..$2795`, `$27BF..$27F5`, `$281F..$2855`) is rewritten to
one of four glyph families:

| family | top row glyphs (7 cells) | bottom row glyphs |
|---|---|---|
| A (f1) | `07 08 09 0A 0B 0C 0D` | `11 12 12 12 12 12 13` |
| B | `01 02 03 04 05 06 00` | `0E 0F 0F 0F 0F 10 00` |
| C | `00 14 15 16 17 00 00` | `00 1C 1D 1D 1E 00 00` |
| D | `00 18 19 1A 1B 00 00` | `00 1F 1D 1D 20 00 00` |

The 25 rewrite events (frames relative to title f1; pair 0 = rows 6-7,
pair 1 = 8-9, pair 2 = 10-11):

```
pair 0: 117 B, 524 A, 1699 C, 2017 A, 3324 B, 3721 D, 4059 B
pair 1: 274 B, 978 D, 1980 B, 2612 D, 2862 B, 3336 A, 4065 B
pair 2: 280 C, 541 D, 749 A, 1158 C, 1381 B, 2136 A, 3065 D,
        3362 A, 3558 C, 3760 B, 4168 A
```

The events are the screen-RAM diff frames from the trace (the 6/12/14-byte
writes are the same four families with partially unchanged bytes).

## NES implementation

- **Family A** stays the existing f1 sprite set in
  `src/nes/gfx_title_boats.c` (tiles at sprite CHR 15..33, 13/13/12
  descriptors, art offsets 6/6/0).
- **Families B/C/D** are extracted from one fully visible Atari frame each
  (`attract_timeout` f241 band 0, f361 band 2, f700 band 2), resampled with
  the same 0.8x rule as the scene generator, and emitted by
  `tools/gen_nes_titlefams.py` into `src/nes/gfx_titlefams.c/.h`:
  44 CHR tiles, per-boat descriptor counts/artmin/artmax and
  3 x 42-byte descriptor blocks (3 bytes per sprite: dx, dy, local tile).
  The generator verifies reconstruction from descriptors+tiles.
  Each family's left art pixel is anchored at family A's artmin for that
  boat (6, 6, 0) so a family switch does not jump.
- **Runtime** `src/nes/title_fams.c` (bank 2): `tf_reset()` loads family A
  and sets `tf_frame=1` on the first title frame; `tf_step()` increments the
  frame and applies the scheduled event (sorted event table, one per frame).
  On a change it copies the new family's descriptors into
  `title_desc_ram[]` (3 x 42-byte RAM slots) adding the absolute CHR tile
  base (A: 15; B/C/D: 186 = `GFX_LSUB_CLIP_BASE`). The title frame path in
  `src/nes/nes_display.c` calls these under `SWITCH_ROM(2)`/`SWITCH_ROM(0)`
  (only when no upload is active; the first title frame calls `tf_reset`).
  The fixed-bank `title_build_oam` asm reads the RAM descriptors (absolute
  tile bytes, per-boat count and 42-byte slot offset).
- **CHR area sharing:** the play sprite art `gfx_lsub_chr` is 138 main
  tiles at 48..185 plus 42 left-edge clip tiles at 186..227
  (`GFX_LSUB_MAIN_TILES` / `GFX_LSUB_CLIP_BASE` / `GFX_LSUB_CLIP_TILES`,
  added by `tools/gen_nes_sprites.py`). The title boat/wake families B/C/D
  are uploaded at 186..229:
  - boot plan and title scene plan upload `gd_tf_chr` (bank 2) there;
  - play scene plan uploads the clip tail (`gfx_lsub_chr + 138*16`,
    source pointer set in `upload_scene`) there, so the title and play
    scenes each restore their own tiles on every scene switch.
  The play plan array is non-const because SDCC rejects a constant
  initializer with a banked array plus offset.
- **Motion:** the one-way boat motion (previous user directive) is unchanged;
  the Atari's alternating direction/pause schedule is not re-introduced.
- **Loop:** the event schedule repeats every 4400 title frames (the length of
  the evidence trace). The Atari's f3555 attract re-init timing is not
  separately modelled.

## Verification (lead, 2026-12-17)

- `python tools/gen_nes_titlefams.py`: all four families reconstruct exactly;
  44 tiles.
- `./build.ps1`: BUILD OK, ROM 65,552 B, `_CODE` C000-FA5C,
  `_CODE_1` 16,143 B (free 241), `_CODE_2` 1,826 B (free 14,558),
  free RAM 212 B. Bank guards added to `build.ps1` for `_CODE_1/_CODE_2`.
- `tests/nes_flow.mjs` on the final ROM: FLOW PASS (all HUD checks,
  single-player blank P1 row + SELECT toggles).
- `tests/nes_title_fams.mjs`: TITLE FAMS PASS through tf_frame 1300
  (events f117/f274/f280/f524/f541/f749/f978/f1158; family state, descriptor
  counts and first tile per boat), and the full run through 4200 frames
  (see `lead_probe_out/` evidence). Real Mesen title frames at tf
  130/300/560/1000 viewed against the decoded Atari frames
  (`lead_probe_out/nes_title_f*.png`, `lead_probe_out/title_fams_compare.png`;
  the NES one-way positions differ from the Atari scroll positions, the art
  families match).
- Real play frames after START viewed (`shots/remediation/postfams_*.png`):
  play scene, ships/mines and left-edge clips render after the play upload.

## Residuals / not user-playtested

- User playtest pending (`[~]` in `BUGS&FEATS.md`).
- Exact boat x positions do not follow the Atari HSCROL direction/pause
  schedule (one-way motion kept by user request); the family-change frames do
  follow the Atari trace.
- The title schedule loops every 4400 frames; the Atari trace beyond 4400
  frames was not captured.
- The art bitmaps are extracted from single Atari frames (B/C/D); sub-cell
  resample phase differences of ±1 px are possible vs the Atari scroll.

## 2026-12-17 - trace-driven title motion (second playtest)

The family schedule alone was not enough: with the fixed one-way 0.8-px/frame animation, the Atari event frames landed while boats were mid-screen and the C/D motorboats faced against their motion. 	ools/gen_nes_titlefams.py now also emits gd_tf_motion (per-frame Atari S deltas for visible rows 6/8/10 from the 4400-frame trace, packed 4x2 bits) and the 19 LMS repoint jumps; 	itle_fams.c applies them to the shared 	itle_boat_x in 1/5 NES-px units in 	f_step. The old 	itle_anim_step was removed. 	ests/nes_title_fams.mjs checks the resulting positions and that both the old and new art are fully off-screen at every event (TITLE FAMS PASS through tf_frame 4200).

Note: the bonus-message banner overlap fix is in nes_display.c/banner_plan_done and BUGS&FEATS.md; it does not alter title motion.
