# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-15 · **Branch:** `qwen4-test` (nothing staged or committed) ·
**Phase:** Stage 0 measurements done; stopped at gates **G0** (display/runtime path) and
**G1** (0.8x screen fit) for the user's decision. No game port code yet.

## Current state

- **`docs/FEASIBILITY.md`** has the Stage 0 report: Atari profiles, DLI/raster events,
  0.8x previews, NES spike measurements and the G0 options. Read that first.
- **Atari measurements:** `tests/data/atari_profile_*.json` (7 scenarios,
  `tools/atari_profile_stage0.py`), `tests/data/atari_raster_play.json` /
  `atari_raster_title.json` (per-frame LMS/HSCROL/palette trace,
  `tools/atari_raster_trace.py`), `tests/data/atari_raster_events.json`
  (`tools/atari_raster_events.py`). Dense play was 3 targets + 3 shots in 600 frames;
  bonus used a forced score/timer to enter the real branch; attract handled by the
  countdown.
- **Previews:** `shots/stage0/preview_{title,play,bonus}_compare.png` and
  `preview_*_08x_256x216.png` / `preview_*_nes_256x240.png`
  (`tools/atari_capture_stage0.py`, `tools/make_08_preview.py`).
- **NES spike (local unsloth Qwen4 builder, lead-verified):**
  - Base per-line palette+scroll kernel: `tests/feasibility/`, ROM
    `build/feasibility/seawolf_spike.nes`. Measured: NMI+vsync 1,073-1,077
    cycles; kernel band 20,869; window B 2,984-2,990; frame 29,778-29,783;
    C 7-sprite update 3,354-3,657; free ~4.1-4.5k. Palette writes at dots
    221-243 are ignored and its scroll writes are not all in hblank -> visual
    event output is **not validated** (CPU numbers are valid).
  - Lead-verified scroll-only variant: `tests/feasibility/scroll_only/`, ROM
    `build/feasibility/scroll_only.nes`; `_spike_mode` 1 = X-only kernel
    (sprite-0 hit line 79, band 13,027, `$2005` in hblank dots 272-294), 0 =
    skip kernel. Free: mode 1 ~11,990-12,320; mode 0 **25,040-25,346**.
    Fine-X rows verified against the tile pattern with 0 mismatch.
  - Probe: `tests/verify_feasibility_spike.mjs` (Mesen MCP, 9100); results
    `tests/data/nes_spike_probe*.json`, shots `shots/stage0/nes_spike_*.png`.
- **Builder status:** two local Qwen4 subagents were used this session; the first
  produced the base spike files and was stopped; the replacement was stopped at
  the end of Stage 0. Both are now inactive and no emulator process is running.
  Only one local model server exists (`llama-server`, shared slots) and it is
  VRAM-constrained: run **one** Qwen4 subagent at a time.

## Gate questions (next session starts here)

1. **G0:** default-mapper full-span per-line kernel is ruled out by measurement.
   Options in `docs/FEASIBILITY.md` section 5: **A** default mapper with no
   per-frame raster (pre-shifted tiles/CHR rows, palette/CHBASE baked into
   attributes; measured no-kernel budget ~25k); **B** MMC3 scanline IRQ
   (separate sub-project, needs approval); **C** optimized scroll-only kernel
   + asm OAM (marginal ~14.5-15.5k after asm, no margin); **D** reduced fidelity
   (not recommended). Recommendation: investigate A first; only ask for B if A
   cannot fit. A custom NMI/crt0 saves ~200 cycles and is not a blocker.
2. **G1:** accept the proposed 0.8x horizontal fit (256x216, vertical 1:1) or
   pick an alternative after judging `shots/stage0/preview_*_compare.png`.

Do not start Stage 1/2 implementation until the gates are answered. If the user
chooses A, the immediate next work is Stage 1 (survey/spec/assets) and
quantifying tile variants/palette fit; if B, plan the MMC3 sub-project first.

## Key verified Atari facts (details in `docs/FEASIBILITY.md` and the plan)

- XEX `xex/Seawolf II.xex` is 14,477 bytes, SHA-256 `70ab5622...3914603`; code
  loads at `$0400-$3BFF`, entry `$0600` after relocator. Gameplay runs in the
  deferred VBI `$0965`; 13 DLIs/frame; display list at `$051F`.
- Per-frame raster requirement is only 8 HSCROL row-pair fine-X events; palette
  and CHBASE changes are **static within** 600 play + 300 title frames (OPTION
  level changes were not traced; Stage 1 must check).
  OS VBI restores `COLBK=COLOR4` (`$02C8=$36`) and `CHBASE=CHBAS` (`$02F4=$38`).
  Scrolling rows: screen 7-18 and 21-24 (targets, background waves, players);
  HSCROL counters 0-3.
- Atari active work (excluding idle spin) is ~13,774-15,026 cycles/frame across
  title, play, player-1, bonus and timer-return scenarios; total 29,868/frame.
- Controls/flow/sound notes remain in `PORTING_PLAN.md` section 2; the final
  spec is still Stage 1 work.

## Open items

- Pre-shifted-tile/CHR version of the moving rows has not been built; no-kernel
  mode 0 measured CPU budget only, not tile workload.
- Palette fit (13 static DLI bands vs four BG palettes/attributes) is a
  Stage 1/3 G4 check; no colour compromise chosen.
- Sound inventory, input mapping and gameplay RE are Stages 1-6.
- Base builder spike palette visual test remains failed/unvalidated; keep it as
  the CPU baseline or repair its palette timing if the timed-kernel path is ever
  revisited.

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan (original) | `PORTING_PLAN.md` |
| **Stage 0 report (read this)** | `docs/FEASIBILITY.md` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| Stage 0 tools | `tools/atari_profile_stage0.py`, `atari_raster_trace.py`, `atari_raster_events.py`, `atari_capture_stage0.py`, `make_08_preview.py` |
| Stage 0 data | `tests/data/` |
| NES spike + probe | `tests/feasibility/`, `tests/verify_feasibility_spike.mjs` |
| Raw recon artifacts | `assets/atari/extracted/`, `assets/atari/runtime/boot/`, `docs/atari_disasm*.txt` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit
`AGENTS.md` for status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy
process you started (this session started one AltirraBridgeServer and one
MesenCE-MCP; the Qwen4 builder has been stopped).
