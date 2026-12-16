# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (st5-nmi) · **Branch:** working tree only (Stages 2-5 tasks leave
changes uncommitted for the lead) · **Phase: Stage 5 complete incl. on-screen HUD text** —
own NMI upload path replaced GBDK's VRAM queue. **ROM rebuilt, NOT play-tested** — checklists
in `docs/STAGE4_GAMEPLAY.md` §7 and `docs/STAGE5_FLOW.md` §5. Gate G2 (input map) still open.

## Current state

- **Stages 1-4 (done):** see `docs/ATARI_RE_SPEC.md`, `docs/STAGE2_BUILD.md`,
  `docs/STAGE3_DISPLAY.md`, `docs/STAGE4_GAMEPLAY.md`.
- **Stage 5 (2026-12-16, working tree):** flow rules ported and tested — mode machine,
  SELECT/OPTION edges, START enter/re-init, timer expiry -> attract + best copy, bonus
  message latch, rank/high-score/message layouts. **HUD text rows now render** via
  `src/nes/nes_nmi.s` (own NMI: OAM DMA + HUD ring drain <=6 tiles/vblank + scene-plan
  flood 144 B/vblank + sys_time; vector patched by `build.ps1`; never touches
  `$0100-$01FF`), `nes_upload.c` (plan chunks; scene CHR at `$1000`, glyphs `$1C80`,
  sprites `$0000`, palettes as chunks) and `nes_hud.c` (16-slot dirty ring).
  Two render bugs found while verifying are fixed (scene map chunk overwriting
  mid-upload HUD tiles; GBDK queue-based palette/sprite path never drained) — record +
  gotchas in `docs/STAGE5_FIX_NOTES.md`.
- **Tests on the final ROM:** `nes_flow.mjs` 18/18 (six HUD nametable checks re-enabled,
  expectations read from live state), `nes_display.mjs` 13/13, `nes_smoke.mjs` 5/5,
  `nes_gameplay.mjs` 21/21, host parity 340 frames / 0 mismatch.
- **Screenshot caveat:** `mesen_take_screenshot` returns corrupted frames on this host
  (capture pipeline broken, PPU readbacks fine). Visual evidence = PPU-state composite:
  `tools/ppu_composite.mjs` -> `shots/stage5/composite_{title,play_hud}.png` (HUD text
  visible). Emulator-native shots need a host with a working capture path.
- **Budgets:** ROM 65,552 B (PRG 65,536); free internal RAM 755 B; scenes 200 tiles each +
  glyph tiles 200-247 (`src/nes/gfx_text.{c,h}`, regenerate with
  `python tools/gen_nes_display.py --emit-text`).

## Next steps (stage order)

1. **User playtest** of `roms/seawolf2.nes` (checklists above); feed bugs to `BUGS&FEATS.md`.
   HUD entry is `[~]` pending that confirmation.
2. **Stage 6 sound** from the 4e state flags.

## Open items

- Record-path latch geometry unresolved; residual documented in `BUGS&FEATS.md` (no rule
  guessed — goldens contradictory).
- Stage 3/4 display limits: `docs/STAGE3_DISPLAY.md` §6, `docs/STAGE4_GAMEPLAY.md` §6.
- Scene switch blanks the picture ~0.5 s while the flood runs (accepted trade-off).
- Host screenshot capture broken (see above); composite tool is the workaround.