# PROGRESS — append-only history

History and rationale log. `HANDOFF.md` is the current state. Do not rewrite or reorder entries; append new ones at the end.
Once this file is long, find an entry with `Select-String -Path PROGRESS.md -Pattern '<title fragment>' -SimpleMatch` and read only that entry. Titles are stable; line numbers drift.
History of the completed NES phase: `archive/nes/PROGRESS.md` (read-only archive, kept for reference).

### 2026-12-17 - Phase 1 (NES) completed, accepted by the user, and archived

- User final playtest of the round-3 ROM (`F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D`): "All playtests are green." The NES port is accepted; all user-facing bug entries were confirmed and marked `[x]` in `archive/nes/BUGS&FEATS.md`.
- NES phase docs moved to `archive/nes/` (`HANDOFF.md`, `PROGRESS.md`, `BUGS&FEATS.md`, `PORTING_PLAN.md`, `NEXT_SESSION.md`); fresh root `HANDOFF.md`/`PROGRESS.md`/`BUGS&FEATS.md` created for the next session; technical base (`docs/`, `tools/`, `tests/`, `src/`, `assets/atari/extracted/`) kept at root. `lead_probe_out/` added to `.gitignore` (local scratch/evidence). Committed and pushed on `qwen4-test` per the user's instruction.
- Next phase: Game Boy (GBC/DMG) not started - needs user go-ahead and its own plan. Known NES technical debt (pacing stalls on the final ROM, stale tests on F21ED900, sound gate not re-run on final, etc.) is listed in `archive/nes/HANDOFF.md`.

### 2026-12-17 - NES polish: HUD P1 score fix + title boat/wake art-family animation

- User post-acceptance bug report (ROM F21ED900): "HUD does not reflect atari. It shows scores even for P1 gameplay. Water is not animated as on ATARI." The user also asked for subagents at low reasoning effort (high overthought) and for the working provider/model (DeepSeek via opencode-go) after the default provider's quota was exhausted. Lead verified every subagent result; the first HUD fix was done by a subagent that died before reporting, a second verification subagent found an extra P1 byte bug, and the lead finished and tested the title-water work.
- HUD P1 score row: `src/nes/nes_hud.c` cells 65..72 emit the blank glyph while `sw_os[OS_PLAYER]==0` (Atari `$0FA6-$0FCB` runs X=`$04C7`..0; right `[SCORE]` label and pips stay); `OS_PLAYER` added to the HUD snapshot/change detection so SELECT updates the row. Extra bug fixed: P1 digits read `$04C1/$04C3/$04C5` (was `$04C2/$04C4/$04C6`); `tests/nes_flow.mjs` now uses a distinct non-zero P1 score and checks the corrected interleaved bytes.
- Title water: the missing animation was the Atari's periodic rewrite of the boat/wake glyph art in the three scrolling water row-pairs (four families A=f1, B, C, D; 25 screen-RAM events in `tests/data/atari_trace_attract_timeout.json` over 4400 frames). Implemented `tools/gen_nes_titlefams.py` -> `src/nes/gfx_titlefams.c/.h` (44 sprite tiles, B/C/D; family A stays in `gfx_title_boats.c`), `src/nes/title_fams.c` (bank 2; reset/step event schedule, RAM descriptor copies, 3x42-byte stride, absolute tile base A=15 / B/C/D=186), and `src/nes/nes_display.c` title OAM asm reads the RAM descriptors; title frame path calls `tf_reset`/`tf_step` under `SWITCH_ROM(2)`. Sprite CHR area 186..229 is shared: boot/title scene plans upload the title families, play scene plan uploads the play left-edge clip variants; `tools/gen_nes_sprites.py` now emits `GFX_LSUB_MAIN_TILES=138`, `GFX_LSUB_CLIP_BASE=186`, `GFX_LSUB_CLIP_TILES=42` in `gfx_display_lsub.h` (C blob unchanged). `build.ps1` compiles `gfx_titlefams.c`/`title_fams.c` with `-Wf-bo2` and guards `_CODE_1/_CODE_2`. One-way title traffic kept per the earlier user directive; schedule loops every 4400 frames; design/evidence in `docs/TITLE_FAMS.md`.
- Verification: `python tools/gen_nes_titlefams.py` reconstruction ok (44 tiles); `./build.ps1` BUILD OK, ROM 65,552 B, `_CODE` C000-FA5C, `_CODE_1` free 241, `_CODE_2` 1,826 B (free 14,558), free RAM 212 B; `tests/nes_flow.mjs` FLOW PASS; new `tests/nes_title_fams.mjs` TITLE FAMS PASS through tf_frame 1300 and 4200 (all 25 events, family state/count/first tile). Real Mesen frames viewed at tf 130/300/560/1000 against decoded Atari frames and play frames after START. Final ROM SHA-256 `075D09383A88D4D95AE9F2CC4B210E93856DC0E9BFA6C5480E8F26C271538D50`. User playtest pending; `BUGS&FEATS.md` entries `[~]`; `HANDOFF.md` rewritten.

### 2026-12-17 - NES polish follow-up: bonus message, title motion (user playtest 2)

- User report after the first polish ROM: bonus message still left-aligned and threshold zeros trimmed at the end; title ships swap sprites mid-screen and motorboats scroll backwards; portion of lower-layer mines disappear randomly.
- Bonus message: 
es_hud.c row 20 now 25 cells at cols 4..28 (text 4..22, six BCD digits 23..28 from $30AF/$30AE + trailing 00); HUD_CELLS bonus span updated in 	ools/gen_nes_display.py; title/play scenes regenerated. 	ests/nes_flow.mjs FLOW PASS.
- Title motion: 	ools/gen_nes_titlefams.py now extracts the Atari S deltas per frame (visible rows 6/8/10) into gd_tf_motion[3][1100] + 19 jump records; 	itle_fams.c applies them in 1/5 NES-px units in 	f_step, replacing the fixed-bank one-way 	itle_anim_step; 	itle_boat_x shared. 	ests/nes_title_fams.mjs TITLE FAMS PASS at 1300 and 4200 frames with event boats off-screen and expected x.
- Mines: real-Mesen probe (560 frames, single-player, up to 3 shots) found no mine missing from OAM and none dropped by the 8-sprite scanline limit; CHR clip tiles verified. Not reproduced; left open [ ] pending user repro details (the Atari record blit zeroes both +/-40-cell windows permanently).
- Final ROM 65,552 B, SHA-256 23C3D670D01792E75FE99A816C0A9A803CCB51D6B38A7B5CDB9A1F60D7311BA5; Mesen stopped. User playtest pending.

### 2026-12-17 - bonus message middle erased by type-7 banner (user screenshot)

- User: first bonus message ok, second bonus info cut off / middle not visible (screenshot showed NEXT at cols 4-7 and 24000 at cols 24-28 only).
- Root cause: the type-7 SUPER SUB banner BG rows 19-20 cols 9..23 overlap the bonus message row (NT row 20 cols 4..28); hiding the banner restored the plain play tiles (gd_play_banner_restore) and erased the message cells under it, while the HUD shadow still claimed they were current so they were not repainted.
- Fix: 
es_display.c banner_plan_done() calls hud_invalidate() when the banner hide plan completes (!play_banner_shown); show does not invalidate.
- Real-Mesen probe reproduced the banner covering cols 9..23 and verified full message + digits return after hide; 	ests/nes_flow.mjs adds a ST_BANNER show/hide regression check, FLOW PASS. Final ROM 65,552 B SHA-256 AE77A6EC934F80BF4ECE258F8063136079575D77D94B92D4006E9212AA5ACA28; Mesen stopped. Bonus layout item confirmed [x]; banner item [~] playtest pending.
