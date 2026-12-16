# BUGS & FEATS

Status: `[ ]` open · `[~]` fixed, waiting for the user's playtest · `[x]` confirmed in play by the user · `[-]` not being pursued.

# BUGS

# FEATURES

- [ ] Stage 4: playfield-explosion RECORD path not latched in the port (`src/objects.c`
  `ob_collision_scan`): the Atari's `$3095-$309C` latch is GTIA missile/player-vs-playfield
  pixel overlap; goldens show latch=8 frames without records and record-creating frames whose
  shot-life values do not reduce to a row band, so the 4b row-band proxy cannot reproduce it
  faithfully. Record arrays/blit/SFX stay in place for Stage 5 once the geometry is recovered
  (candidate: per-column playfield pixel map of rows 13-18 + target X overlap, from Altirra).
  Hits/score work without it. [stage4]
- [ ] Stage 4 display: regenerated play scene (from `play_idle 0`) renders the HUD text rows on
  a dark background (that golden frame's HUD rows sample dark); sky-band palette coarseness and
  sprite-proxy targets as in `docs/STAGE3_DISPLAY.md` §6. Stage 5 HUD reflow should fix both.
- [ ] Gate G2: input map D14 implemented as provisional (pad0 A/START/SELECT/B, pad1 A/arrows);
  user confirmation pending. [stage4]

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
