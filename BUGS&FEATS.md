# BUGS & FEATS

Status: `[ ]` open · `[~]` fixed, waiting for the user's playtest · `[x]` confirmed in play by the user · `[-]` not being pursued.

History: `archive/nes/BUGS&FEATS.md` (Phase 1 NES - all user-confirmed items `[x]`; final user playtest 2026-12-17: "All playtests are green").
Phase 1 (NES) was accepted, then the user reported two new bugs on the accepted ROM (see below); NES polish is being done on the existing `qwen4-test` working tree.

# BUGS

## NES polish (user reports, 2026-12-17, after the accepted F21ED900 playtest)

Second playtest report (bonus message, title motion, mines):

- [x] **"NEXT BONUS" message left-aligned and threshold zeros trimmed.** User playtest
  2026-12-17: "First bonus info looks ok now." The port drew the
  message from NT row 20 col 0 with only the four digits of `$30AF`/`$30AE`; the Atari draws
  25 chars centred at cols 8..32 of 40 (`NEXT BONUS TIME AT ` + 6 BCD digits, e.g. `009500`;
  `$30AF`, `$30AE`, trailing `00` byte). 32-column NES layout now starts at col 4: 19 text
  cells cols 4..22 (HUD cells 0..18) and six digits cols 23..28 (cells 19..24; last two are
  the trailing `00`). `src/nes/nes_hud.c` cell table/groups expanded 73 -> 75 cells;
  `tools/gen_nes_display.py` HUD_CELLS bonus span changed to cols 4..28; title/play scenes
  regenerated (`play_idle 1 --mask-engine-rows`, `title_attract 1 --mask-engine-rows
  --emit-text`). Verified: `./build.ps1` BUILD OK; `tests/nes_flow.mjs` FLOW PASS including
  text at cols 4..22, six live digits at 23..28 and 25-cell blank on latch clear. First
  bonus message confirmed in play by the user 2026-12-17.

- [~] **Second bonus info cut off: middle of the message not visible.** User screenshot:
  row 20 showed only `NEXT` (cols 4-7) and `24000` (cols 24-28); cols 8-23 were blank.
  Root cause: the type-7 SUPER SUB banner's 16px art lives at NT rows 19-20 cols 9..23,
  directly covering the middle of the bonus-message row (NT row 20 cols 4..28).  Hiding
  the banner restored the plain play-scene tiles (`gd_play_banner_restore`), erasing the
  runtime message cells under it; the HUD shadow still claimed those cells were written,
  so they were never repainted.  Fix in `src/nes/nes_display.c` `banner_plan_done()`:
  when the hide plan completes (`!play_banner_shown`) call `hud_invalidate()` so the
  message (and whole HUD) is re-emitted; the show plan does not invalidate (the banner
  must keep covering the row).  Reproduced with a real-Mesen probe: while the banner is
  shown cols 9..23 hold banner tiles; after it hides the bonus message and threshold are
  restored.  `tests/nes_flow.mjs` now pokes ST_BANNER, waits for the hide and checks the
  full message + 6 digits: FLOW PASS.  User playtest pending.

- [~] **Title ships swap sprites mid-screen and motorboats scroll backwards.** The family
  schedule from the Atari trace was applied while the boats followed a fixed one-way
  0.8-px/frame approximation, so the Atari event frames fired at the wrong boat positions
  (mid-screen) and the C/D motorboat art scrolled opposite to its facing. `title_fams.c`
  now also drives the boat x from the Atari trace: `gd_tf_motion` stores the per-frame S
  deltas for visible rows 6/8/10 (packed 4x2 bits, 3 x 1100 B, bank 2) with the 19 LMS
  repoints in `gd_tf_jmp_*`; x is tracked in 1/5 NES-px units (0.8 px/frame) and `tf_step`
  applies them with the art-family events. The fixed-bank one-way `title_anim_step` was
  removed; `title_boat_x` is now the shared runtime array. Verified: `tests/nes_title_fams.mjs`
  TITLE FAMS PASS through tf_frame 4200 (all 25 events, family/descriptor/tile checks, boat
  positions at frames 100/117/280/300/541/600/1000/2000/3000/4000, and old+new art fully
  off-screen at every event; the C/D post-event motion now matches their facing). User
  playtest pending.

- [ ] **Lower-layer mines appear to disappear randomly.** Investigation so far does not
  reproduce a rendering/logic loss in single-player: a real-Mesen probe of 560 stepped
  frames (60 no-fire + 500 holding fire, 3 concurrent shots max) compared every frame's
  OAM entries against the expected visible/dead mine copies (mine tiles 158/220..226 in
  entries 26..40/63) and the PPU 8-sprite-per-scanline rank: 0 frames with a mine missing
  from OAM and 0 hidden by the scanline limit; CHR clip tiles verified present after the
  play upload. The mine renderer faithfully removes copies whose cells `gs_wave_dead`
  marks (shared collision logic, Atari cell bytes 13,260/13,260 validated), and the Atari
  record blit zeroes two 5-cell windows (the hit and its +/-40-cell counterpart), which can
  leave later gaps that look random but are Atari behaviour. **Needs the user's repro
  details (and whether it is single-player or two-player) before changing anything.**

First playtest report (HUD P1 row, title water):

- [~] **HUD shows P1 score digits in single-player.** The runtime HUD drew the P1 score digit
  block (and its inverse pads) at NT row 26 cols 24..31 even when `$04C7` is 0 (single-player).
  The Atari `$0FA6-$0FCB` HUD score rows run X = `$04C7`..0: with `$04C7=0` only the P0 score
  row is drawn; the right `[SCORE]` label and both ammo-pip groups stay visible, the P1 digit
  row is blank. With `$04C7=1` (two-player toggle) both score rows are drawn. Fix in
  `src/nes/nes_hud.c`: cells 65..72 emit the blank glyph while `sw_os[OS_PLAYER]==0`; the
  player flag is snapshotted and watched like the other HUD state so the row clears at boot and
  updates on SELECT. A second P1 HUD bug found while verifying: the P1 digits read the wrong
  interleaved bytes (`$04C2/$04C4/$04C6` instead of `$04C1/$04C3/$04C5`); fixed to the odd
  bytes. `tests/nes_flow.mjs` now uses a distinct non-zero P1 score and checks the corrected
  P0/P1 byte pairs. Verified: `./build.ps1` BUILD OK, `tests/nes_flow.mjs` FLOW PASS
  (title boot blank P1 row + label present, play single-player blank P1 row, SELECT toggle
  on/off with real P1 digits), real Mesen title frames show the blank P1 row. User playtest
  pending.

- [~] **Water is not animated as on the Atari.** Title Atari rows 6-11 (three scrolling row
  pairs) are not just three moving boats: the boat/wake glyph art in each strip is rewritten
  over time to other families (the "moving water waves" the user sees). The NES title only
  ever showed the f1 boat art; the Atari screen-RAM rewrites replace the 7-cell top+bottom
  block with one of four glyph families (A=f1, B, C, D) at 25 event frames over the 4400-frame
  trace. Implemented: `tools/gen_nes_titlefams.py` extracts B/C/D into
  `src/nes/gfx_titlefams.c/.h` (44 CHR tiles, bank 2); `src/nes/title_fams.c` applies the
  Atari event schedule per row-pair (25 events, loops every 4400 frames) and copies the
  current family's descriptors into RAM; the fixed-bank title OAM builder reads them; the
  sprite CHR area 186..229 is shared between title families (title scene upload) and the play
  left-edge clip variants (play scene upload), with `gfx_lsub_chr` split into 138 main + 42
  clip tiles via `tools/gen_nes_sprites.py`. The initially kept one-way boat traffic was
  superseded by the second playtest report (see the Atari trace-driven motion entry above).
  Evidence/verification: `docs/TITLE_FAMS.md`; `tests/nes_title_fams.mjs` TITLE
  FAMS PASS through tf_frame 4200 (all 25 events, family state + descriptor count + first
  sprite tile per boat); `tests/nes_flow.mjs` FLOW PASS; real Mesen title frames viewed at
  tf frames 130/300/560/1000 vs decoded Atari frames; real play frames checked after START
  (left-edge clips render). User playtest pending.

# FEATURES

No features in progress. See `archive/nes/BUGS&FEATS.md` for the NES feature history and
`PORTING_PLAN.md` (archived) / the future GB plan for scope.
