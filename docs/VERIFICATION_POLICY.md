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
| Atari re-verify | the display decode reproduces `shots/recon/atari_*.png` pixel-by-pixel from the live capture (title + play); the 14 state scenarios + 5 validators re-run on a fresh AltirraBridgeServer | pending |
| S2 scaffold | clean `build.ps1` + real Mesen boot frame of a known placeholder vs expected | pending |
| S3 display | real Mesen title and play frames vs Atari reference: side-by-side + pixel diff, lead-inspected | pending |
| S4 gameplay | scripted real-input Mesen session vs Atari trace at the same frames (position, shots, hits, score, timer): frames + state | pending |
| S5 flow | attract -> play -> round end -> bonus -> return with two players, screens compared; title disappears on START | pending |
| S6 sound | APU register trace from a real run vs live POKEY inventory, plus the user's listen | pending |
| S7 polish | full regression, both controllers, worst-case profile, playtest | pending |
