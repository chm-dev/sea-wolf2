# Stage 7 - playtest checklist (user runs this; the ROM is built but NOT play-tested)

ROM: `roms/seawolf2.nes` (65,552 B, built 2026-12-16, SHA-256 `35CB12E1...A3A4`).
Emulator: Mesen (or any mapper-30/UNROM-style NES emulator). Consolidates
`docs/STAGE4_GAMEPLAY.md` §7 + `docs/STAGE5_FLOW.md` §5 + `docs/STAGE6_SOUND.md` §6.
Report what you see in `BUGS&FEATS.md`; entries stay `[~]` until you confirm them.

Controller map (D14, provisional — gate G2): pad0 A = fire, pad0 ←/→ = move,
pad0 START/SELECT/B = console START / last-player / OPTION(level). Pad1 A/←/→ =
player 1 (second controller). Up/down do nothing (as in the original).

## A. Boot and attract

1. **Boot** → title/attract screen (converted title scene; static art — the original's
   attract demo targets are NOT animated in the port, known deviation). Targets-as-sprites
   do not drift here; that is expected.
2. Listen: **three-voice title tune** starts (two chip squares + one hollow triangle),
   steps every 3 frames; every ~6.4 s there is a ~6.4 s silent block, then it resumes.
   *Expected compromise (G4-1): the original's 4th melodic voice is absent.*
3. Press **SELECT** → last-player index toggles (state `$04C7`; no visible change expected
   on the title screen). Press **B** → level flag toggles (`$04CE`; rank word ADMIRAL/ENSIGN
   would change if the HUD were up — on the title art it is baked).

## B. Start and basic play

4. Press **START** → play scene loads (~0.5 s blank while the scene streams in — known
   trade-off). Two player boats on the lower rows, four surface boats, HUD rows at the
   bottom (the Stage-4 dark HUD band is filled by the live HUD text now).
5. Listen: **audio cuts to silence immediately** on START (INIT mute), title stops.
6. Hold **RIGHT** → your boat slides right ~1 px/frame; at the right edge it stops
   (x=$C8). Hold **LEFT** → stops at x=$37.
7. Hold **A** → shots rise from your boat every ~33 frames; after 4 shots the gun locks
   (reload ≈152 frames, the word **RELOAD** appears in the HUD row and ammo pips empty),
   then firing resumes. Shots that reach a target row burst it (star-dither sprite).
8. Watch the HUD while playing: score digits (both players' rows), round timer counting
   down from 99, ammo pips, rank word + high score row, and (after a bonus round) the
   **NEXT BONUS TIME AT ....** message row.
9. Listen: **fire** = short rising zip that dies out (quiet by design on both machines —
   G4-5; if completely inaudible on your setup that matches the original's character).
   **Hit a target** = descending boom with a clear loud→soft fade (~1 s).

## C. Sound presence effects (during play)

10. When certain targets (types 5/6) are alive: a **buzzing noise layer** pulses in a
    16-frame pattern and stops when they die. *Expected compromise (G4-4): the original's
    exact burr rate is approximated.*
11. When the special slot-1 target (type 7) is alive: a **steady mid tone (~330 Hz)** while
    it lives, gone when it dies. *Expected compromise (G4-3): the original's slow volume
    fade on this tone is absent.* (Type-7 spawns are rare/RNG-gated — be patient.)

## D. Round end, best score, bonus continuation

12. **Do nothing for ~99 s** → timer hits 00: if your score does not reach the threshold the
    game returns to the attract/title screen (tune resumes) and the **best score is kept**
    (shown on the high-score row after the next START/round). Faster option: trust the
    automated expiry test; or just let it run out.
13. **Bonus continuation (how to see it):** score points first (hits add BCD value per target
    type), then let the timer expire. If either player's score ≥ the current threshold,
    instead of returning to attract the game prints **NEXT BONUS TIME AT ....**, raises the
    threshold, resets the timer to 30 s and **continues the round**. Repeat for higher
    thresholds. (First threshold is low — a handful of hits should qualify.)
14. Press **START** again at any time → fresh round: scores cleared, timer back to 99,
    best retained. START during play restarts the round (same as the original).

## E. Two-player / controller 2 (gate G2 confirmation)

15. Press **SELECT** once (title or play) → two-player mode (`$04C7`=1): both boats are
    live and the HUD shows both score rows.
16. On a **second controller (port 1)**: A fires and ←/→ move **player 1's boat** (the other
    one; its shots use the second score row / slots 4-7). Both ports can fire simultaneously.
    *Note for the record: the test harness (MesenCE-MCP) can only drive port 0, so this path
    was verified in source + host parity but NOT live in the emulator — your playtest is the
    confirmation. If port 1 does nothing, report it; the fix would be a direct `$4016/$4017`
    strobe reader (see `docs/STAGE7_REPORT.md` §3).*
17. Round-end evaluates both players regardless of which is "last"; best-score copy scans
    player 1 then player 0 (state-level, matches the original).

## F. Visual check without a working screenshot path (this dev host)

18. On this machine `mesen_take_screenshot` returns corrupted frames; the visual evidence used
    during the port is the **PPU-state composite**: `shots/stage5/composite_title.png` and
    `shots/stage5/composite_play_hud.png` (rendered from live PPU nametable/CHR/palette state
    by `tools/ppu_composite.mjs`; sprites not composited). In the play composite check: rank
    word, high-score digits, SCORE/TIME labels, score digits, ammo pips, RELOAD word.
19. If screenshots work on your machine, compare against the composites and the original
    captures in `shots/recon/` — expect the documented deviations (0.8x width, merged water
    bands, sprite-proxy targets) rather than pixel equality.

## G. What is NOT a bug (known deviations, full list in `docs/STAGE7_REPORT.md` §6)

- Static attract screen (no demo-target animation), ~0.5 s blank on scene switches.
- No splash/record "spray" on playfield hits (latch geometry unresolved — open RE item).
- Title tune is 3 voices; ch4 tone has no fade; ch3 buzz rate approximated; shot zip quiet.
- Targets/shots are sprite proxies of the original's scrolling-row glyphs; provisional glyph
  mapping; up to the 8-sprites-per-line limit in dense moments (same class as the original).
- RNG preserves spawn odds, not the exact POKEY sequence — spawn order differs from any
  specific Atari run.
- No sound while the console keys are "held" (no NES equivalent); press-edge inputs without
  the original's 3-frame toggle latency.