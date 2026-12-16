# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (st6-sound) · **Branch:** working tree only (Stages 2-6 tasks leave
changes uncommitted for the lead) · **Phase: Stage 6 (sound) complete.** **ROM rebuilt, NOT
play-tested or listened to** — sound checklist in `docs/STAGE6_SOUND.md` §6, gameplay checklists
in `docs/STAGE4_GAMEPLAY.md` §7 / `docs/STAGE5_FLOW.md` §5. Next: Stage 7 (polish, regression,
handover). Gate G2 (input map) still open.

## Current state

- **Stages 1-5 (done):** see `docs/ATARI_RE_SPEC.md`, `docs/STAGE2_BUILD.md`,
  `docs/STAGE3_DISPLAY.md`, `docs/STAGE4_GAMEPLAY.md`, `docs/STAGE5_FLOW.md` (+ `STAGE5_FIX_NOTES.md`).
- **Stage 6 (2026-12-16, working tree):** POKEY→2A03 driver `src/nes/nes_sound.c/.h`, hooked in
  `nes_boot.c` (boot init + one step per frame after `game_frame()`). Allocation: pulse1 = title v1
  / shot SFX, pulse2 = title v2 / boom SFX, triangle = title v3 / ch4 tone, noise = ch3 hiss
  (silent in attract); title voice 4 dropped (G4 over-capacity — options + rationale in
  `docs/STAGE6_SOUND.md` §1). Conversion `f = 63920/(2*(AUDF+1))`, pulse `P = 7(A+1)/2 - 1`,
  triangle `T = 7(A+1)/4 - 1` (workspace-documented; the 1.79 MHz reading was considered and
  rejected — §2). Pre-decrement SFX indexing, odd-`$14` parity, boom index-32 edge write, INIT
  mute on START/timeout-reinit all reproduced and state-verified; console-hold mute has no NES
  input equivalent (documented, not faked).
- **Tests on the final ROM:** `nes_sound.mjs` **12/12** (per-frame APU ring sampler vs the
  ported state bytes — title tune tables/envelopes, INIT mute, shot+boom envelope schedules
  incl. the edge-32 write, ch3 noise pattern, ch4 triangle), `nes_gameplay` 21/21, `nes_flow`
  18/18, `nes_display` 13/13, `nes_smoke` 5/5, host parity 340 frames / 0 mismatch. Details +
  real output: `docs/STAGE6_SOUND.md` §5; data `tests/data/nes_sound.json`.
- **Budgets:** ROM 65,552 B (PRG 65,536 — sound code fits the fixed bank, size unchanged);
  free internal RAM **736 B** (sound state costs 19 B); scenes 200 tiles each + glyph tiles
  200-247 (`src/nes/gfx_text.{c,h}`, regenerate with
  `python tools/gen_nes_display.py --emit-text`).
- **Screenshot caveat:** `mesen_take_screenshot` returns corrupted frames on this host
  (capture pipeline broken, PPU readbacks fine). Visual evidence = PPU-state composite:
  `tools/ppu_composite.mjs` -> `shots/stage5/composite_{title,play_hud}.png`.

## Next steps

1. **User playtest + listen** to `roms/seawolf2.nes`: sound checklist `docs/STAGE6_SOUND.md`
   §6 (title tune, INIT mute, shot zip, boom fade, ch3 buzz, ch4 tone), gameplay checklists
   above. Feed results to `BUGS&FEATS.md`.
2. **Stage 7 - polish, regression, handover** (`PORTING_PLAN.md` §4): final pass over tests,
   docs, budget report; archive phase files per `AGENTS.md`.

## Open items

- Record-path latch geometry unresolved; residual documented in `BUGS&FEATS.md` (no rule
  guessed — goldens contradictory).
- Stage 3/4 display limits: `docs/STAGE3_DISPLAY.md` §6, `docs/STAGE4_GAMEPLAY.md` §6.
- Scene switch blanks the picture ~0.5 s while the flood runs (accepted trade-off).
- Host screenshot capture broken (see above); composite tool is the workaround.
- Sound known limits (dropped title voice, triangle timbre, ch4 fade, ch3 noise rate,
  near-inaudible shot): `docs/STAGE6_SOUND.md` §7. Audible-result claims are *[H]* until the
  user listens.