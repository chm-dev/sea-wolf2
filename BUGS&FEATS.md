# BUGS & FEATS

Status: `[ ]` open · `[~]` fixed, waiting for the user's playtest · `[x]` confirmed in play by the user · `[-]` not being pursued.

# BUGS

## USER PLAYTEST 2026-12-16 (after the display fixes, ROM built 2026-12-16 ~16:00, commit 591c31c)
The user ran the ROM in Mesen. Title is now closer to the original. Their verdict, verbatim
summarised (details in `NEXT_SESSION.md`):
- [~] **Text layout: title/HUD shifted right and off screen** — TITLE DONE 2026-12-16 (baked re-layout, real frame `shots/remediation/gate_title_v8.png`): SEAWOLF II centred 7-23, LEVEL: 0-5, ADMIRAL 0-6, HIGH/SCORE:/000000 25-30, EPYX 8-23, BALLY/MIDWAY 4-27. HUD RE-LAID-OUT for 32 cols (real frames gate_title_v8/gate_play_v8): row 24 [SCORE] 0-6, [TIME] 13-18 (centred), [SCORE] 25-31 (right edge); row 25 scores 0-7 / 24-31, pips 8-13 / 18-23, timer 15-16. Runtime HUD streams over the masked title scene too (hud_gt_base fixed at boot) and renders black/navy like the title. Black sub fixed 2026-12-16 (see below; real frames gate_title_v9/gate_play_v9). User confirmation pending.
  1:1 text was NOT re-laid-out for the 32-column NES screen). Title and subtitles must be
  **centered**; `LEVEL: ADMIRAL` should be moved somewhere else; HUD must be **squeezed and
  reorganised** to fit the screen (currently right-hand SCORE/score and part of BALLY/MIDWAY
  are cut off at the 32-column nametable edge; measured: Atari text spans cols 2-37 title,
  3-37 HUD).
- [~] **Black (left) sub is the wrong sprite / inverted colours, weird outline.** FIXED
  2026-12-16, real frames `shots/remediation/gate_title_v9.png` and `gate_play_v9.png` (user
  playtest pending): the left sub now renders as a solid black hull with brown/grey trim, like
  the Atari. Cause: ANTIC mode 4 is a FIVE-colour character mode — screen-code bit 7 switches
  the `11` pixel pattern from PF2 to PF3=COLPF3 (`$D019`, never written by the game; OS VBI
  loads it from shadow `$02C7` = `$00`). The sub art ($B8-$C0, the left-hand boat row) is
  drawn with those codes; the decoder treated bit 7 as a pixel complement and mapped the
  art to PF2 (`$2A` gold), producing the inverted gold outline. Live proof: capture sub
  colours are `$00/$04/$24/$98` (no `$2A`; pixel-identical to the normal boat art $38-$40
  except every gold pixel is black); disabling P/M DMA (GRACTL=0) leaves the sub unchanged
  (so it is playfield, not PMG); per-scanline GTIA walk shows COLPF3=`$00` always.
  Fixes: `tools/analyse_display.py` (mode-4 fifth-colour rule; `INIT` gets PF3=`$00`),
  `tools/gen_nes_display.py` (engine palette [fill, ink, e1, e2] no longer picks the ink
  colour in top2 and reserved engine palettes are eligible for cells the picture cover
  cannot complete, so the shared 16x16 cells keep the black hull + brown trim). Regenerated
  title+play, build OK 65,552 B, all checks green (see PROGRESS 2026-12-16).
- [ ] **Gameplay is completely botched** — everything about it is wrong (the user's words).
  Gameplay code (`src/game.c`, `src/objects.c`) has not been touched since the stop (3d2f9a9);
  the previous "gameplay wrong" report stands unresolved. Needs the deep-dive in
  `NEXT_SESSION.md` §3.

## USER FOLLOW-UP 2026-12-16 20:05 (title screen: next task BEFORE gameplay; info in NEXT_SESSION §0)

- [ ] **Title water gradient / palette.** User: "find palette which would replicate water
  gradient from atari". Atari water is 3 bands: 0x94 (0,72,157) rows 45-82, 0x96 (0,110,197)
  rows 83-130, 0x98 (42,136,224) rows 131-215. NES currently: 0x94 -> NES 28 (teal), 0x96 and
  0x98 both -> NES 17 (sea) so the gradient collapses. Two verified causes: (1) the NES PPU
  renders palette index 0 as the universal backdrop $3F00, but the generator puts per-cell
  colours at entry 0 (palettes 1/2) -> the real frame loses the flat 0x36 sky band and the
  green hills (shown as backdrop sea); render_scene.py repeats the mistake. (2) the
  Atari->NES nearest-colour table is not Mesen's palette. Plan: fix the cover to keep entry 0
  = backdrop (1 backdrop + 4x3 = 13 colours), choose 3 water blues measured in Mesen, update
  render_scene.py + the real-frame check. Details/evidence in NEXT_SESSION §0A.
- [ ] **Title is dynamic on the Atari; NES title is a static bake.** User: "ships and boats
  are scrolling through the playfield and water waves are moving". Verified: only the three
  top row-pairs (visible rows 6-7, 8-9, 10-11 = y 48-95, surface boats + wave/ripple art)
  move; rows 6-9 scroll left ~1 px/frame, rows 10-11 right; counters $3008[0..2] cycle every
  2 frames with LMS +-1 on wrap; everything else static. Port title has no scroll strips
  (scroll_variants 0); the play scene's pre-shifted strip mechanism is the model. Details in
  NEXT_SESSION §0B.

- [~] **G0-1 (2026-12-16, remediation) Flat blue screen / screen offset follows PPU writes.**
  Real Mesen frame was a uniform blue field. Root cause: the hand-written NMI
  (`src/nes/nes_nmi.s`) wrote `$2006` for the HUD ring and upload chunks and never restored
  the PPU scroll/address latch. Fix: write `$2006,0 $2006,0 $2005,0 $2005,0` at the end of
  every NMI. Verified in the real frame: title renders (`shots/remediation/fixed_title.png`),
  scroll `(0,0)`. User playtest pending. [remediation]
- [~] **G0-2 (2026-12-16, remediation) Play scene was the title picture.** Generated from
  `play_idle f0`; frame 0 still has the title display-list page. Regenerated from `play_idle
  f1`. Real play frame now has the play layout (`shots/remediation/v3_02_after_start.png`);
  still sparse (display decode gap below). [remediation]
- [~] **Display decode incomplete (confirmed 2026-12-16).** The decode of the play frame
  misses boats/submarine/sun/clouds and flattens the hills; `compare_display.py` reports
  84-87% while the art is absent (`shots/remediation/cmp_play_f0.png`, `cmp_play_f1.png`).
  Title decode is partial too. Needs a from-scratch decode against the real Altirra captures
  before any display gate can pass. **Update 2026-12-16:** the sub/boat rows are resolved
  (mode-4 fifth colour PF3; see the black-sub entry); the remaining decode gap is the GTIA
  player/missile overlay on the surface-boat rows (4 players at HPOSP `$303B-$303E`,
  SIZEP=0, shapes `$341C/$351C/$3620/$3720`, COLPM `$0C/$0C/$0E/$0E` → `$2A` at DLI2; live
  on/off diff = ~500 px in rows 13-92 of the title). Not needed for the sub fix. [remediation]
- [~] **HUD text garbled at play** in the real frame after the play-scene regeneration (left
  column glyphs). Check HUD glyph base/CHR layout (`nes_hud.c`, `gd_play_chr`). Fixed
  2026-12-16: `hud_gt_base` is set for both scenes (title boot + `begin_scene_upload`), the
  HUD rows are masked whole-row in both scenes and the 32-col layout streams over them; real
  frames `gate_title_v9.png` / `gate_play_v9.png` show clean SCORE/TIME/score/pips. User
  confirmation pending. [remediation]
- [~] NES picture rendered as monochrome stripes/garbage on exact emulators (user report
  2026-12-16: Mesen + FCEUX both showed horizontal stripes; every harness gate so far read PPU
  *RAM* or model composites, and this host's MCP screenshot path is untrustworthy, so nothing
  caught it). Reproduced live via MesenCE-MCP (stable capture of the broken frame). Two root
  causes, both fixed:
  1. **PPUCTRL pattern-table select inverted.** `nes_disp_init` left GBDK crt0's
     `shadow_PPUCTRL = $88` (NMI + `PPUCTRL_SPR_CHR`): background patterns fetched from CHR
     `$0000` (sprite art + zeros) and sprites from `$1000` (scene art) - the reverse of the
     upload plan (scene/glyph CHR at `$1000`, sprite CHR at `$0000`). `nes_upload.c`'s comment
     misread PPUMASK bit 4 as the BG selector; the BG selector is PPUCTRL bit 4
     (`PPUCTRL_BG_CHR`). Fix: `nes_display.c:nes_disp_init` sets
     `shadow_PPUCTRL = NMI|PPUCTRL_BG_CHR` ($90) and writes `PPUCTRL` directly.
  2. **Scene palette chunks declared the wrong bank.** `gd_title_pal`/`gd_play_pal` live in the
     bank-1 `gfx_display_*.c` files, but `UP_PAL_TITLE`/`UP_PAL_PLAY` passed `bank = 0`, so the
     NMI read fixed-bank bytes at the `$8000`-window addresses: `$3F04-$3F13` came out uniform
     garbage and the whole picture lost its colours. Fix: bank field 1 in
     `src/nes/nes_upload.c`.
  Verified after rebuild: PPUCTRL reads back BG=$1000/OBJ=$0000, palette RAM equals the source
  tables, sprites hidden in attract, scroll 0; full suite green (smoke 5/5, display 13/13,
  gameplay 21/21, flow 18/18, sound 14/14, host parity 340 frames / 0 mismatches); ROM
  SHA-256 `026DFC7D...`. User confirmation in their own Mesen/FCEUX window pending.
  Note: the MCP screenshot path on this host remains unreliable for pixel evidence (uniform/
  sliced frames); state readbacks are the trustworthy gate here. [post-handoff]

# FEATURES

- [ ] Stage 4: playfield-explosion RECORD path not latched in the port (`src/objects.c`
  `ob_collision_scan`): the Atari's `$3095-$309C` latch is GTIA missile/player-vs-playfield
  pixel overlap; goldens show latch=8 frames without records and record-creating frames whose
  shot-life values do not reduce to a row band, so the 4b row-band proxy cannot reproduce it
  faithfully. Record arrays/blit/SFX stay in place for Stage 5 once the geometry is recovered
  (candidate: per-column playfield pixel map of rows 13-18 + target X overlap, from Altirra).
  Hits/score work without it. [stage4]
- [~] Stage 4 display: regenerated play scene (from `play_idle 0`) renders the HUD text rows on
  a dark background (that golden frame's HUD rows sample dark); sky-band palette coarseness and
  sprite-proxy targets as in `docs/STAGE3_DISPLAY.md` §6. ~~Stage 5 HUD reflow should fix both.~~
  **HUD rows fixed 2026-12-16** by the Stage 5 NMI upload path (`nes_flow.mjs` HUD checks pass
  against live state); palette coarseness/sprite-proxy targets remain as documented limits.
  Pending user playtest confirmation. [stage4/stage5]
- [ ] Gate G2: input map D14 implemented as provisional (pad0 A/START/SELECT/B, pad1 A/arrows);
  user confirmation pending. Controller-2 path is source- and host-parity-verified but could
  **not** be driven live: MesenCE-MCP `mesen_input_override` exposes port 0 only
  (`docs/STAGE7_REPORT.md` §3). User two-player playtest (`docs/PLAYTEST.md` §E) is the
  end-to-end confirmation. [stage4/stage7]

### 2026-12-16 - Stage 4 built, not play-tested (user handoff)

ROM `roms/seawolf2.nes` (65,552 B). Lead re-ran the automated checks: build OK (no warnings),
host parity 340 frames 0 mismatches, gameplay test 21/21 PASS on a fresh Mesen. The
playtest checklist is `docs/STAGE4_GAMEPLAY.md` §7: boot->attract, START->play, hold
RIGHT/LEFT (move + clamps), hold A (33-frame cadence, 4-shot magazine, reload lock, target
bursts), SELECT/B = last-player/level, idle ~99 s -> round end -> attract (best kept), START
again -> fresh round. Known gaps at this stage: no on-screen score/time digits (HUD/message
rows from state are Stage 5), no sound (Stage 6), targets drawn as sprite proxies, no
splash/record path (latch bit-3 GTIA geometry not yet reduced to a rule), D14 input map
provisional (G2 open). Status: [~] playtest pending.

- [~] Stage 5: NES HUD text rows (score/time/ammo/rank/message) do not render. State side is
  ported and RAM-verified; the write path is blocked: GBDK's VRAM transfer buffer is
  `$0100-$01FF` = lower half of the hardware stack (`gbdk/lib/nes/global.s`), so deep call
  stacks destroy queued bytes mid-drain (probe C4); mixing a scene burst with small per-tile
  queue writes corrupts the whole transfer (probe C5); raw `PPUADDR`/`PPUDATA` writes from
  main context never reach the panel in this MesenCE-MCP build (probes D/D1/E). Probes in
  `tests/chrprobe/`, matrix in `docs/STAGE5_FLOW.md` §3. Candidate fixes listed there.
  **Fixed 2026-12-16** (playtest pending): own NMI upload path (`src/nes/nes_nmi.s`,
  `nes_upload.c`, `nes_hud.c`) bypasses the GBDK queue entirely; two further render bugs
  found while verifying (scene map chunk overwriting mid-upload HUD tiles; queue-based
  palette/sprite path + wrong pattern-table base) also fixed — record in
  `docs/STAGE5_FIX_NOTES.md`. `nes_flow.mjs` 18/18 incl. the six re-enabled HUD checks.
  [stage5]
- [~] Stage 5: record/splash latch — decision: **no software rule derived**; the goldens are
  contradictory (8 latch frames without records vs record-creating frames whose shot-life does
  not reduce to a row band), so guessing would violate "do not guess". Residual: needs an
  Altirra capture of the GTIA collision registers per frame around record events to derive
  the geometry (per-column playfield pixel map). Record arrays/blit/SFX remain in place,
  un-latched. [stage5]

- [~] Stage 6: sound implemented - title tune + all four in-play effects on the 2A03
  (`src/nes/nes_sound.c`, hooks in `nes_boot.c`; details + real test output in
  `docs/STAGE6_SOUND.md`). `tests/nes_sound.mjs` 12/12 on the built ROM. Pending: user
  LISTEN pass per the checklist in `docs/STAGE6_SOUND.md` §6 (title tune incl. the dropped
  4th voice, START->mute, shot zip, boom fade, ch3 buzz, ch4 tone). Known approximations
  (G4 compromises) listed in §7. [stage6]

# STAGE 7 NOTES (2026-12-16, regression/polish pass - no new bugs found)

- [ ] Note: dense-window CPU work grew from ~12.0k (Stage 4 profile) to **~24.8k
  cycles/frame** (Stage 7 profile: Stage 5 HUD per-frame 76-cell scan ~6-7k + Stage 6 sound
  step + NMI path); 60.1 fps held with ~17% headroom (budget 29,780). Not a defect - recorded
  so a future feature doesn't spend the remaining headroom blind. First optimisation target
  if needed: `hud_update` (rescan-all-cells -> change-driven). Evidence:
  `docs/STAGE7_REPORT.md` §4, `build/stage7/profiler_dense.txt`.
- Full suite re-run on the final ROM, all green: smoke 5/5, display 13/13, gameplay 21/21,
  flow 18/18, sound 14/14, host parity 340 frames / 0 mismatches. No fixes were required in
  Stage 7. Playtest checklist: `docs/PLAYTEST.md`.
