# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (st7-blackfix: post-handoff render-bug fix) · **Branch:** working tree
only (Stages 2-7 tasks leave changes uncommitted for the lead) · **Phase: Stage 7 (polish,
regression, handover) complete + one post-handoff hardware-render fix; NES port awaiting the
user's playtest.**

## Current state

- **Stages 1-7 done + post-handoff fix.** Final ROM `roms/seawolf2.nes` (65,552 B,
  SHA-256 `026DFC7D...`; PRG 65,536; mapper 30, CHR-RAM, vertical, no battery) — **built,
  NOT play-tested**. Post-handoff the user reported a striped/monochrome picture in Mesen +
  FCEUX; two bugs found and fixed (`nes_display.c` PPUCTRL pattern-table select was inverted
  vs the upload plan; `nes_upload.c` palette chunks declared bank 0 but the palette arrays
  live in bank 1). Full suite green on the fixed ROM (2026-12-16): smoke 5/5, display 13/13,
  gameplay 21/21, flow 18/18, sound 14/14, host parity 340 frames / 0 mismatches. Details:
  `docs/STAGE7_REPORT.md` §9; entry in `BUGS&FEATS.md`. Budgets: free internal RAM 736 B,
  `_CODE` C000-EC56 (fixed-bank guard passes), scenes 200 tiles each + glyphs 200-247 + 15
  sprite tiles. Dense-window profile: 60.1 fps held, ~24.8k work cycles/frame of 29,780
  (~17% headroom).
- **Reports:** side-by-side + budgets + deviations: `docs/STAGE7_REPORT.md`; consolidated
  user checklist: `docs/PLAYTEST.md`; stage docs `docs/STAGE2..6_*.md` (each has its own
  checklist sections, now superseded by `PLAYTEST.md`).
- **Known-deviation highlights** (full list `docs/STAGE7_REPORT.md` §6): title voice 4
  dropped, triangle timbre ×2, ch4 fade lost, ch3 noise rate approximated, shot near-
  inaudible (faithful); 0.8x fit + quantised fine scroll; text reflowed 1:1; splash/record
  path un-latched (latch geometry unresolved — open RE item); attract static (no demo
  targets); ~0.5 s blank on scene switch; press-edge inputs, no console-hold mute;
  RNG odds-preserving, not POKEY-phase; palette merges + 3 unresolved source values *[H]*.
- **Controller 2 (D14):** wired in source and covered by host parity, but MesenCE-MCP can
  only drive port 0 — the live two-controller check is the user's (`PLAYTEST.md` §E).
  Gate G2 still open pending that confirmation.

## Next steps

1. **User playtest** `roms/seawolf2.nes` with `docs/PLAYTEST.md` (boot→attract, START,
   move/fire/reload + HUD, type-5/6/7 sounds, round end + best score, bonus continuation,
   two-player via controller 2, sound pass). **First check the picture**: the post-handoff
   striped/monochrome-render bug is fixed (`docs/STAGE7_REPORT.md` §9) — confirm title/play
   render in colour in the user's Mesen/FCEUX. Feed results into `BUGS&FEATS.md`; confirmed
   items flip `[~]` → `[x]`.
2. After confirmation: NES phase complete → start `GB_PORT_PLAN.md` (PORTING_PLAN §4
   Stage 7 exit rule). Optionally close the palette probe (3 unresolved values) and the
   record/splash latch RE item (Altirra GTIA capture) — both tracked in `BUGS&FEATS.md`.

## Open items

- Record/splash latch geometry unresolved (`BUGS&FEATS.md`; no rule guessed — goldens
  contradictory). Next: Altirra per-frame GTIA collision capture or pixel-level model.
- Gate G2 (input map, incl. controller-2 live confirmation) — user playtest.
- All `[~]` entries (stage 4/5/6 fixes) await the user's playtest/listen.
- Palette: 3 unresolved source colours (`$04/$24/$2A`), conditional fit *[H]* — one
  Altirra probe closes it (`docs/atari_palette_fit.md` §1).
- Scene switch blanks the picture ~0.5 s while the flood runs (accepted trade-off).
- Mesen screenshot capture broken on this host; visual evidence = PPU composites
  (`tools/ppu_composite.mjs`, `shots/stage5/`).