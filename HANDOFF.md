# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-15 · **Branch:** `qwen4-test` (nothing staged or committed) ·
**Phase:** Stage 1 in progress — step 1 (address map + live anchors) done and lead-reviewed;
steps 2-7 still open. No game port code yet.

## Current state

- **Stage 1 step 1 done (2026-12-15):**
  - `docs/atari_symbols.md` — verified address map (ZP, OS area, image layout, state vars,
    29 routines, DLI/VBI architecture, recon-claim verdicts, open questions), every claim
    tagged [V-live] / [V-stat] / [H]. Lead-reviewed and corrected (see §14 there).
  - `assets/atari/extracted/atari_symbols.json` — 109 symbols + 29 routines, machine-readable.
  - `tools/atari_live.py` (reusable AltirraBridge helpers), `tools/atari_verify_anchor.py`,
    `tools/atari_xref.py`.
  - `tests/data/atari_anchor_verify.json` — 13/13 live checks pass; lead re-ran the script
    (2026-12-15 16:56) and it passed; the script quits the emulator it used.
- **Lead corrections to the subagent's step-1 work** (all applied): `$155F-$1572` is NOT orphan
  code — it is the reachable in-game continuation of the `$153F` DLI handler (`$04C6` test at
  `$155A`; `BNE $1562` attract / fallthrough `JMP $14B6`), handler range `$153F-$1573`;
  `$04C6` write sites completed (`$0619`, `$1121`, `$1128`); DLI dispatch indexing is normal
  load-X-then-tail-`INC` (no "stale-X quirk"); `$3000` INC wording fixed.
- **Step-1 facts worth knowing now:**
  - `$D019` is never written anywhere; the 6 store sites are to `$D01A` (COLBK):
    `$13FD`, `$1419`, `$1444`, `$1495`, `$1554`, `$1588`. (Earlier `$14ED`->D019 claim retracted.)
  - DLI chain: head `$13F0` -> `$140C` -> `$1428` -> `$1453`, then the pair of tables
    `$15B8/$15C6` (14 entries) select the following handlers (`$14A7`x9, `$153F`, `$1573`,
    `$14EB`, `$1505`, `$1522`); event index `$3002` is loaded by each handler, incremented in
    the shared tail `$14B6`.
  - PMBASE write only at `$06FD` (`$30` -> PM base `$3000`); boat shape cells at
    `$341C/$351C/$3620/$3720` (copied from `$0945+`).
  - Timeout: `$04CC/$04CD` init `$00/$8F`; VBI decrements it 16-bit every frame; foreground
    restarts (clear + `JMP ($000A)` = `$0600`) as soon as high byte is `$01-$7F`, i.e. after
    **4,096 frames (~68 s)** from init — the plan's "8F00 frames (~10.2 min)" is wrong.
  - `$022F` (SDMCTL shadow) init `$3E` (`$0758`), cleared `$00` at `$085E` just before the
    START path re-runs init; `$026F` = GPRIOR shadow (`$11` at `$0765`). `$02FC` is reused as
    the console-key latch (`$FF` / `$0A`).
  - Legacy/unreachable: `$0400-$0432` (IOCB/CIO blob), `$0506-$051E` (trampoline),
    `$1998-$1AA9` (disk menu, direct IOCB0 — not DSKINV), legacy DL at `$1AAA+`.
    `$15E4-$1997` (634/948 nonzero) and `$0433-$0505` (63/211) are still unidentified data.
- **Stage 0 assets stay valid:** `docs/FEASIBILITY.md`, `tests/data/atari_profile_*.json`,
  `atari_raster_*.json`, previews in `shots/stage0/`; NES spike facts in HANDOFF history.
- **Builder/working notes:** the orchestration rules (DeepSeek Flash lead, one local
  `seppia`/`qwen4-35b-a3b` subagent at a time with `reasoning_effort: xhigh`, verify every
  outcome) are now in `AGENTS.md` §Orchestration. `s1-symbols` finished and is inactive; no
  AltirraBridgeServer / Mesen / Gearboy is running. The Windows workspace-write denials were a
  file-permission issue; the `tools` folder got a full-control entry and the session was
  switched to full access.

## Gate decisions (user, 2026-12-15)

- **G0: option A — default GBDK-2020 NES mapper, no per-frame raster kernel.** Default mapper
  and CHR-RAM; moving-row fine-X/coarse variants are pre-shifted into tiles/CHR and updated as
  dirty tiles; static palette/CHBASE bands baked into the four BG palettes/attributes (palette
  fit remains a G4 check). No MMC3, no full-span timed kernel. Custom NMI/`crt0` optional.
- **G1: 0.8x fit accepted for gameplay art/sprites, fonts/text exempt.** Fonts/text must be
  ported 1:1 and fitted into the 256-pixel-wide NES screen by layout/reflow. The Stage 0
  previews are not a text-layout reference.
- **Deferred:** widening the gameplay area with 1:1 sprites only after the user playtests this
  feature and explicitly calls for it; do not implement it now.

## Next steps (stage order)

Stage 1 continues (steps 2-7 of `PORTING_PLAN.md`), in this order:
1. **Deterministic input scripts** for this game (boot, START, SELECT/OPTION, fire/joystick
   scripts; the copied `mcp_client.mjs`/`atari_trace.py` recipes are not this game's) and
   live captures of every reachable state: attract, high-score table, both options/players,
   play, hits/explosions, bonus/rank messages, reload lockout, timer end and return.
2. **Live traces:** per-frame game variables, display-list values, per-row
   DLI/palette/HSCROL/CHBASE events, PMG positions/shapes, collision latches. Goldens under
   `tests/data/`, screenshots under `shots/recon/`.
3. **Subsystem RE + Python models** (flow/rules, spawn/progression, object tables/movement,
   collision, scoring/bonus/rank/reload, timer/two-player, scroll/animation, RNG) validated
   against the traces.
4. **Asset extraction** into `assets/atari/extracted/`: screens, both charsets, PMG shapes,
   colour tables, sound tables, message/rank strings; plus the G1 additions: 1:1 font
   extraction + 256-pixel text-fit design, complete fine-X/coarse tile/CHR variant counts for
   option A across all states/player indices/OPTION levels, and the static palette/attribute
   fit check (G4 evidence).
5. **Sound inventory** from live play captures (POKEY registers, distortion, volume, timing,
   triggers) — not attract.
6. **`docs/ATARI_RE_SPEC.md`** with every claim *verified* or *hypothesis*; then stop at
   **G2** (NES input mapping) and **G3** (POKEY RANDOM policy).
After Stage 1: Stage 2 scaffolding/build/tests, then Stage 3 display engine (option A).

## Open items

- Option A's pre-shifted-tile/CHR moving rows still need the measured tile workload (Stage 1
  counts / Stage 3 build).
- Fonts/text 1:1 extraction and 256-pixel fit are Stage 1/2 work.
- Palette fit (13 static DLI bands vs four BG palettes/attributes) is a Stage 1/3 G4 check.
- 13 open questions in `docs/atari_symbols.md` §13 (collision latch semantics, target struct
  layout, `$15E4-$1997` data identity, `$054C-$054F` message/DL overlap, etc.).
- Sound inventory, input mapping and gameplay RE are still to do.
- Base builder spike palette visual test remains failed/unvalidated; keep it as the CPU
  baseline only (G0 chose the no-kernel path).

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan (original) | `PORTING_PLAN.md` |
| **Stage 1 address map (new)** | `docs/atari_symbols.md`, `assets/atari/extracted/atari_symbols.json` |
| Anchor live check | `tools/atari_verify_anchor.py`, `tests/data/atari_anchor_verify.json`, `tools/atari_live.py` |
| Stage 0 report | `docs/FEASIBILITY.md` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| Stage 0 tools | `tools/atari_profile_stage0.py`, `atari_raster_trace.py`, `atari_raster_events.py`, `atari_capture_stage0.py`, `make_08_preview.py` |
| Stage 0 data | `tests/data/` |
| NES spike + probe | `tests/feasibility/`, `tests/verify_feasibility_spike.mjs` |
| Raw recon artifacts | `assets/atari/extracted/`, `assets/atari/runtime/boot/`, `docs/atari_disasm*.txt` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit
`AGENTS.md` for status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy process you
started.
