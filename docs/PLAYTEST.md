# Playtest checklist - Seawolf II (NES, Phase 1) - round 2, 2026-12-17

> **FINAL STATUS 2026-12-17:** the user played the round-3 ROM (`F21ED900...`) and reported
> **"All playtests are green."** The NES phase is accepted; this checklist is kept as the record
> of what was tested. Known technical debt (pacing stalls, stale tests, etc.) is listed in
> `archive/nes/HANDOFF.md`.

## Current build to playtest (NES polish, 2026-12-17 second playtest)

- **ROM:** `roms/seawolf2.nes`, 65,552 B, SHA-256
  `AE77A6EC934F80BF4ECE258F8063136079575D77D94B92D4006E9212AA5ACA28` (`./build.ps1`
  BUILD OK; Mesen stopped).
- **Bonus message:** trigger it (score enough / let the timer expire). It must read
  `NEXT BONUS TIME AT 009500`-style with the full **six digits** including the trailing
  `00`, and start at screen col 4 (centred), not col 0. Also let a **type-7 SUPER SUB**
  banner appear and disappear while the message is on screen: the middle of the message
  (under the banner, cols 9..23) must come back after the banner hides. Check the title HUD
  message row too if it appears.
- **Title ships:** watch the title for a minute or more. Boats must **not** change between
  boat/motorboat art while on screen; the motorboats (C/D gold boats) must face and scroll
  in their travel direction; their speed/pauses follow the Atari trace now (boats may pause
  or reverse only off-screen). No mid-screen sprite swaps.
- **HUD in single-player:** the P1 score digits stay blank; the right-hand `[SCORE]` label
  and both pip groups remain visible. In two-player the P1 digits show.
- **Mines:** note whether any mine disappears **without your shot hitting one**: is it
  permanent or a brief flicker; single-player or two-player; were you firing at the time;
  which wave row (upper/middle/lower). The Atari record blit permanently clears the hit
  mine and its 40-cell-away counterpart, so gaps from hits are expected. Details in
  `BUGS&FEATS.md` (the mines item is still open `[ ]`; we could not reproduce it in a
  560-frame single-player probe).

The Phase 1 round-2 checklist below is kept as the historical record; some residuals listed
there were fixed in round 3.

The user runs playtests; the agent does not claim play feel or the final listen. This ROM
is **built and agent-verified but NOT yet play-tested by the user**. Report what you see/hear
in `BUGS&FEATS.md`; entries stay `[~]` until you confirm them in play.

- **ROM:** `roms/seawolf2.nes`, 65,552 B, SHA-256
  `4D981DD5B04D8795F37C5E42595E547A836DA836A7EE4248648823AFF61DD29C` (built 2026-12-17,
  `BUILD OK`, free RAM 488 B). The previous ROM was `8555A55E...` (user-confirmed title
  visuals; see below).
- **Emulator:** Mesen (mapper 30, NTSC, 60.1 fps); any mapper-30 emulator works.
- **Controller map (D14):** Controller 1: **A = fire**, **D-pad left/right = move**,
  **START = START**, **SELECT = last-player / two-player toggle**, **B = OPTION
  (ADMIRAL/ENSIGN)**. Controller 2: **A = fire**, **left/right = move** for player 1.
  **Mesen: Options -> Controllers -> Port 2 = NES Controller** for two-player (workspace
  default is None). Up/down do nothing.
- **User-confirmed 2026-12-17:** "Right tile sub is fine"; "Title screen visually is ok";
  title-music pitch fine; RNG sequence differences accepted (no 1:1 POKEY RNG required).

## What changed in round 2 (2026-12-17)

- **Title music:** the drivers' per-step `$4003/$4007` rewrites were resetting the pulse
  sequencer phase on every step ("jagged / rapidly retriggered"), and the noise channel's
  length counter was never loaded (bass silent). Fixed; all four title voices now sound.
- **Gameplay sound:** the same noise length-counter bug made shot/boom/ch3 silent while the
  type-7 pulse tone worked. Fixed; all gameplay effects are audible.
- **Play objects rewritten from the Atari ground truth:** ships are now the real multi-tile
  multi-colour art (64x16, 0.8x) per target type; the lower-water black mine+trail glyphs
  scroll in the three wave rows; `$303B-$303E` are the four clouds (not boats); shots P0
  black / P1 gold; type-7 shows the "SUPER SUB" banner.
- **Player boats:** P1 gold boat now traverses the full lane (both subs use the Atari
  2*px-128 row-scroll mapping); before, both had half travel.

## A. Boot, title / attract (confirmed OK visually; recheck music)

1. Boot -> title within ~0.5 s; title art (flat orange sky, gold horizon, right-hill slope)
   unchanged and correct. Right/gold sub and left black sub correct.
2. Ships move one way only: rows 6-7 and 8-9 right-to-left, rows 10-11 left-to-right, wrap to
   the entry side, ~0.8 px/frame.
3. **Listen to the title tune:** smooth square/triangle voices without the rapid
   retriggered/buzzy edge of the old ROM; pitch fine; the bass line (voice 4) is now audible
   (it is rendered on NES short-mode noise: judge if its timbre is acceptable); long silent
   block and resume still present.
4. SELECT/B on the title toggle state only (rank/high-score text is baked art - known limit).

## B. START and play

5. START -> play scene (about half a second of upload), player boats at the bottom.
6. **Player boats travel:** hold left/right - P0's black sub moves the full lane (state
   55..200 -> x -16..216 on screen), and in two-player mode P1's gold boat also traverses the
   full lane (was ~90% left / ~65% right before). Both stop at the clamps.
7. **Ships (top water):** multi-colour multi-tile ships (brown/grey/gold; green/gold type 5;
   etc.) of the correct size, entering from the correct screen side, moving 2 Atari px per
   step (every 2nd frame for most types, every frame for types 5/6). Types 7 (inverse
   black/brown/gold "SUPER SUB") and explosions 8/9/A use their real art; the "SUPER SUB"
   banner shows at y~144 while the special target's timer counts down.
8. **Mines (lower water):** black mine-blob + dotted-trail glyphs in three row bands
   (y~96..143), scrolling left/right/left slowly (2 px every 4th frame; 8th at ENSIGN) and
   wrapping; not gold/dot proxies. A shot that hits a mine triggers the playfield explosion
   path (the 8-frame burst glyph the Atari swaps into the mine cells is **not** drawn yet -
   known residual).
9. **Clouds:** four grey/white cloud sprites in the sky (the old ROM drew them as gold
   "surface boats" in the water); they drift 1 px per 256 frames.
10. **Shot art:** P0 shots are black shapes rising from the sub, P1 shots are gold (as in
    the Atari captures); target hit explosions 8/9/A drawn (9/A have a 1-frame art lag).
11. **Sound in play:** shots and explosions are audible noise sweeps again (were silent),
    the type-5/6 buzz, the type-7 tone (unchanged); audio mutes on START, title resumes on
    return.
12. **HUD:** labels/scores/pips/RELOAD/timer as before; timer runs at 60 Hz.
13. **60 Hz:** everything advances one game frame per PPU frame in steady play; there is a
    single 1-frame hitch in the play-scene upload transition (reported, not gated).

## C. Round end, best score, bonus continuation (unchanged from round 1)

14. Timer 00 without qualifying -> attract/title (best kept in state; title HIGH SCORE line
    is baked art - known limit).
15. Score enough, let the timer expire -> "NEXT BONUS TIME AT <threshold>", threshold raised,
    timer 30 s, play continues. START during play restarts the round; START on the title
    starts one.

## D. Two-player (Port 2 = NES Controller)

16. SELECT toggles two-player; both boats live; controller 2 moves/fires P1's gold boat.
17. P1 travel is now full-lane (verified agent-side with real pad-1 input on a private
    Mesen copy: state 0x37..0xC8 -> gold sub x -16..216). Full two-player round/bonus flow
    has still not been played through by a person.

## E. Known residuals (not regressions)

- **Wave-mine vertical phase at play start:** the mine-row scroll tracker starts one scene
  upload late, so at play start the mine bands sit ~13 NES px right of the Atari's phase
  (aligned play_idle rec 412); scroll speed/direction/wrap match. Candidate fix noted in
  HANDOFF.
- **Title bass timbre:** short-mode noise (3 pitches for 5 POKEY bass notes, up to ~9% off;
  rough timbre). High-bit pulse note changes still reset pulse phase (~5 per 250 frames).
  Other sound approximations: triangle timbre, 15/6 volume scaling, play noise multiplexing
  (boom > shot > ch3), ch3 93-step vs POKEY 31-step buzz, console-hold mute, held-START INIT.
- **P0 shot colour is black** in every Atari capture (mechanism unresolved; drawn as
  observed); P1 gold.
- Mine-hit burst cells (glyphs 4F/50/51/52 written into mine cells for ~8 frames) are not
  drawn; target explosion art 9/A lags 1 frame; type-7 banner on/off can lag 1 frame.
- Rare 9th sprite on a line when both players fire in the same band; shots hidden for
  shadow<16 (<=4 frames); ships entering from the left skip the <8 px partial first column;
  0.8x sub-pixel phase +-1 px; one 1-frame pacing hiccup in the scene-upload transition.
- Older residuals: collision latch is still the row-band proxy (GTIA record/splash not
  latched); title rank/high-score text baked; title only the f1 boat art (no f116/273/279
  families or f3555 attract re-init); GTIA P/M overlay residual.
- Accepted by the user: RNG sequence approximation (G3) - not a bug.

## F. How to report

- Add an entry to `BUGS&FEATS.md` with the exact steps, expected Atari behaviour, what
  happened, and a screenshot if possible; include the ROM SHA-256 above.
- Mark `[~]` items `[x]` when confirmed working; describe remaining symptoms. The music/
  sound listen and gameplay feel are yours to judge.
