# Verification Policy (remediation, 2026-12-16)

Written after the user stopped the NES port ("everything is broken - sound, screen,
gameplay, input"). It governs every gate in this project from now on. Read it with
`HANDOFF.md` before any stage work.

## Why this exists

Stage 2-7 were declared complete by tests that could not see the bug:

- The gates read **RAM/state** and **PPU memory** and compared them against tables the
  same generator produced (self-validating composites).
- The **real emulator frame** was never compared against the Atari reference at pixel
  level; the first such comparison happened after the stop and showed a flat blue
  screen.
- `mesen_take_screenshot` was declared "broken on this host". It was not: it was
  returning the true, broken picture (same hash as every `shots/stage7/live_*.png`).
- Failure modes were relabeled ("flake") and percentages on flat colour bands were
  accepted as fidelity.

## The rules

1. **The orchestrator (lead, bigger model) is the only verifier.** A subagent's
   message is a claim, not evidence. "Verified" means the lead ran it itself and looked
   at the result.
2. **Gates are user-visible results.** A stage gate compares a REAL emulator frame
   (Mesen `mesen_take_screenshot`, paused + frame-stepped) or a real APU/POKEY register
   trace against the Atari reference at the same game state: a side-by-side image the
   lead opens and inspects, plus a pixel diff. State/RAM tests are support evidence
   only; they never pass a gate alone.
3. **No self-validating tests.** A test written by the implementer that checks the
   implementer's own assumptions (composites re-derived from the same data) is not
   evidence. The reference side must come from the Atari emulator (captures, traces)
   or from an independent source.
4. **Negative control:** every gate must be shown to FAIL on a perturbed build or
   perturbed reference (non-vacuous). State the perturbation and the observed failure.
5. **"The tool is broken" is never accepted** without proof against a known-good ROM or
   a second emulator. On this host `mesen_take_screenshot` returns the real frame
   (verified 2026-12-16: the current ROM's frame is a uniform blue field).
6. **Percentages are never the sole evidence.** The gate is the picture (and the
   sound). A percentage may be reported alongside the side-by-side only.
7. **The user runs playtests.** The lead does not claim gameplay feel. The lead may
   drive the emulator to collect real frames/registers for a gate.
8. **Evidence is captured in `shots/gates/<gate>/`** (atari side, nes side, side-by-side
   png, diff numbers) and referenced from the stage doc.

## Tool rules learned the hard way (2026-12-16)

- **Screenshots:** `mesen_playback pause` -> wait -> `mesen_step` (PpuFrame) ->
  `mesen_take_screenshot {outputFile}`. Do not trust a screenshot taken mid-run
  without checking `frame=` is stable between two `mesen_get_status` calls.
- **Memory is per-address-space:** `NesPaletteRam` addresses are `0x00-0x1F`,
  `NesNametableRam` is `0x000-0x7FF`, `NesChrRam` is `0x0000-0x1FFF`, `NesSpriteRam`
  is `0x00-0xFF`. Passing `0x3F00`/`0x2000` to those types fails.
- **PPU state:** `mesen_get_state {component:"ppu"}` gives `scanline`, `cycle`,
  `frameCount`, `videoRamAddr`, `scrollX`. `videoRamAddr` is the PPU's address
  latch; a non-zero mid-frame value means PPU writes are leaking into visible
  scanlines (a real bug, not a measurement artifact).
- **Emulator process:** stop the PID you started; never stop another session's.

## Per-stage gate definitions (status 2026-12-16)

| Stage | Gate is user-visible when... | Status |
|---|---|---|
| G0 (now) | the current ROM's real Mesen frame is captured and compared to the Atari title; the G0 defect is documented | **done 2026-12-16: flat blue; cause = NMI leaves the PPU scroll/address latch at the last VRAM address (no `$2005/$2006` restore). Fixed in `nes_nmi.s`; title now renders (`shots/remediation/fixed_title.png`). Negative control: real frame was uniform before the fix and shows the title after (same emulator, same session). Also: play scene was generated from a transitional frame (title DL still active at `play_idle` f0) -> regenerated from f1.** |
| Atari re-verify | the display decode reproduces `shots/recon/atari_*.png` pixel-by-pixel from the live capture (title + play); the 14 state scenarios + 5 validators re-run on a fresh AltirraBridgeServer | **done 2026-12-16: 14/14 scenarios, 69/69 checks, exit 0; 5 host validators exit 0 / 0 mismatches; 18 screenshots hashed** |
| S2 scaffold | clean `build.ps1` + real Mesen boot frame of a known placeholder vs expected | **done: `build.ps1` BUILD OK + real boot frames every session; final ROM 65,552 B, SHA-256 `8555A55E...`** |
| S3 display | real Mesen title and play frames vs Atari reference: side-by-side + pixel diff, lead-inspected | **done 2026-12-17 (agent-verified; user playtest pending): `shots/gates/final/palette_{title,play}/` (side-by-side + bands; both gates PASS), right/gold sub real-frame pixel counts match the corrected decode, left sub 0/4000 px diff, HUD 1:1; `shots/gates/title_finish/`** |
| S4 gameplay | scripted real-input Mesen session vs Atari trace at the same frames (position, shots, hits, score, timer): frames + state | **done 2026-12-17 (agent-verified; user playtest pending): real-input replay, RNG-independent state 0 mismatches in play_idle 410, play_move 610, play_fire 710, p2_fire 610, title_option 400, title_select 400, round_idle_expiry 6001; real frames at play start/target/shot/hit/explosion/reload/move vs Atari; pacing 60 Hz (every delta 1, 300 frames); old-ROM negative control fails; `shots/gates/gameplay_finish/`, `tests/data/nes_replay_*.json`** |
| S5 flow | attract -> play -> round end -> bonus -> return with two players, screens compared; title disappears on START | **done at state/replay/screen level 2026-12-17: `nes_flow.mjs` 19/19 (HUD/nametable + round end/bonus), round_idle_expiry replay game=0 (6001 frames), real frames incl. HUD/RELOAD/bonus row; two-player full bonus flow not yet played by a person (Port 2 = NES Controller; p2_fire replay game=0) - user playtest pending** |
| S6 sound | APU register trace from a real run vs live POKEY inventory, plus the user's listen | **APU trace done 2026-12-17 (agent-verified): title 849 frames / 0 mismatches (4 voices, incl. bass), play 1114 frames / 0 (shot/boom/ch3/ch4, INIT mute), vs real POKEY captures; old ROM 1808 / 478 mismatches; `sound_validate.py --captures` PASS; residuals documented (`STAGE6_SOUND.md`). USER LISTEN PENDING - the final gate.** |
| S7 polish | full regression, both controllers, worst-case profile, playtest | **agent regression green 2026-12-17: title-pixels 25/25, gameplay 22/22, flow 19/19, smoke 5/5, display 13/13, pacing PASS, sound PASS, host parity 340/0, decode/text/scene checks PASS; both controllers: P1 verified live on a private Mesen copy (Port 2 = NES Controller), full user playtest pending** |

**Session 4 (2026-12-16/17):** the main loop had been running at **30 Hz** (per-frame work >
the 29,780-cycle NTSC frame) - the root cause of the title-speed observation and half-rate
gameplay/sound timing. Fixed and verified per frame (`tests/nes_pacing.mjs`: every delta 1 in
attract/play idle/fire held, 300 frames). "Agent-verified" means the lead (orchestrator) ran the
tests and opened the real frames itself; a subagent report is never the evidence. The user's
playtest and listen remain the final gates.

## Round 2 update - 2026-12-17 (after the user's playtest of 8555A55E)

The user's 2026-12-17 feedback: title visuals CONFIRMED ("Right tile sub is fine"; "Title screen
visually is ok. Mark all bugs as done"); title-music pitch fine; RNG approximation accepted.
New defects reported: title music "jagged"/rapidly retriggered; no gameplay sound apart from
the type-7 tone; ships too small; lower-water mines wrong tiles/movement; P1 gold boat travel
clipped (~65% right, ~90% left). Fixed in round 2 (final ROM SHA-256
`4D981DD5B04D8795F37C5E42595E547A836DA836A7EE4248648823AFF61DD29C`, 2026-12-17; fresh subagents
sound-2, gameplay-2, play-re; lead re-ran every gate):

- S3 title: **user-confirmed** 2026-12-17; title branch unchanged since. Palette gates final2
  title PASS.
- S4 gameplay: **agent-verified on the round-2 ROM**: replay play_idle/play_move/play_fire/
  p2_fire game=0 phase=0; pacing 300/300/300/150/150 all deltas 1; ships/mines/clouds/shot/P1
  real frames vs Atari (play_idle aligned: sub rows 2 ink px, horizon/sky 0; mine k-phase
  residual documented); real frames `shots/gates/gameplay_finish/v2/`, lead frames
  `lead_probe_out/lead_verify2/final2_{title,play}.png`. **User playtest pending.**
- S5 flow: flow 19/19, gameplay 22/22, smoke 5/5, display 13/13 on the round-2 ROM; two-player
  full flow still not played through by a person.
- S6 sound: **audible/waveform gate now**: real APU write stream + validated software 2A03
  render, audibility (length counters loaded, enabled, volume) and retrigger/churn accounting.
  Title 848 frames 0 mismatches, 0 avoidable retriggers, 4 voices audible; play 1113/1113
  frames audible, noise RMS 6.56 (pre-round2: noise length 0 -> silent; 75 avoidable pulse
  retriggers). Old ROM negative controls fail the new checks. **User listen pending.**
- S7 polish: agent regression green on final ROM (title-pixels 26/26, gameplay 22/22, flow
  19/19, smoke 5/5, display 13/13, sound 14/14, pacing PASS, palette gates PASS, host parity
  340/0). Residuals in HANDOFF; user playtest/listen remain the final gates.

## Final status - 2026-12-17

The user played the round-3 ROM (`F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D`)
and reported **"All playtests are green."** The NES phase is accepted by the user; all
pending-playtest bug entries are `[x]` in `archive/nes/BUGS&FEATS.md`. Agent-verified gates before
the user's verdict: S3 title (user-confirmed earlier), S4 collisions/objects (true collision model
validated against the Atari traces and probed on the port), S6 sound (audible/waveform gates),
round-3 title/fire/mine fixes. Not re-run on the very final ROM by the lead: full
smoke/display/flow/replay/sound regression and pacing-fire tests (known pacing stalls); these and
other technical debt are recorded in `archive/nes/HANDOFF.md` for the next session. The user's
final playtest is the accepting gate.
