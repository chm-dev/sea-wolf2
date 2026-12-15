# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-15 · **Branch:** `qwen4-test` (nothing staged or committed) ·
**Phase:** Stage 1 in progress — steps 1-2 done and lead-reviewed; steps 3-7 open. No game
port code yet.

## Current state

- **Stage 1 step 1 done (2026-12-15):** `docs/atari_symbols.md` (address map, 29 routines,
  DLI/VBI architecture, 13 open questions in §13, corrections log §14, claims tagged
  [V-live]/[V-stat]/[H]); `assets/atari/extracted/atari_symbols.json` (109 symbols);
  `tools/atari_live.py` (reusable AltirraBridge helpers), `tools/atari_verify_anchor.py`
  (13/13 live checks, re-run by lead), `tools/atari_xref.py`.
- **Stage 1 step 2 done (2026-12-15), both halves lead-reviewed and accepted:**
  `tools/atari_states.py` = deterministic real-input state-capture runner (no pokes, no
  forced state; every scenario from a fresh boot: NTSC `config`, `fresh()`, `boot(XEX)`,
  320-frame wait, ready-verified). 14 scenarios, 69/69 checks, 18 screenshots, exit 0 iff
  all checks pass; `a.quit()` at the end unless `--no-quit`. Manifest
  `tests/data/atari_states.json`, screenshots `shots/recon/atari_<name>.png`, evidence and
  claim tags in `docs/atari_states.md` (§0 constants/boot, §1 scenario table, §2-§8 mechanics,
  §4 unknowns, §9 corrections, §3/§10 determinism).
  - Scenarios (order): `title_attract`, `title_select_player1`, `title_option_ensign`,
    `title_option1_player1`, `play_idle`, `play_player1`, `play_option1_player1`,
    `play_move_edges`, `play_fire_reload`, `timer_end_return` (first half); `play_hits_score`
    (incl. explosion 08->09->0A->despawn), `bonus_rank_message`, `play_high_score`,
    `play_rank_ensign` (second half).
  - Run: start a fresh `AltirraBridgeServer` (info/ALTIRRA_BRIDGE_NOTES.md), then
    `python tools/atari_states.py --token <token>` (the full 14-scenario run takes about
    10-15 min headless; the long ones are the natural-expiry scenarios, 5954-7782 frames
    each). `--scenario name[,name]` overwrites the manifest with just that subset — finish
    with a full `--scenario all` run.
    Determinism: one full run per fresh server; two fresh-server runs gave 0-field manifest
    diff (ignoring `meta.generated_utc`) and 18/18 identical screenshot sha256. A reused
    server's first boot can land 1 frame late vs INIT_ATTRACT (title PNG phase only) — always
    use a fresh server per run.
  - Verified facts the next task needs: boot/title page = high-score/rank page; SELECT
    toggles `$04C7` (player) and OPTION toggles `$04CE` (rank page: ADMIRAL/ENSIGN) with
    ~2-3 frame latency, no double toggle while held; START sets `$04C6=0` in 1 frame. Player X
    is `$308D`/`$308E` (init `$60`/`$A0`, clamps `$37`/`$C8`, 1/frame, STICK bits 2/3 active-low);
    `$302F-$3032` are shot slots 4-7 X (the brief's "player X `$302F`" was wrong). Boat X
    `$303B-$303E` drifts once per 256 frames (`$11C4-$11CD`). Fire: 4 shots then reload lock
    `$303F=$98` on wrap, cooldown `$3043=$20`, 33-frame cadence, auto-refire while held after
    lock+cooldown; HUD shows a "RELOAD" label while locked. Timer: `$3087` BCD seconds (99), `$3088`
    0-59 divider, `$3089` NOT a simple elapsed-seconds counter (`$63`/`$81` seen). Natural
    expiry at ~5930 frames after START: `$30A6` INC, threshold re-arm BCD(5+45×`$30A6`), flags
    `$30A8/$30A9` re-evaluated only there vs `$30AE/$30AF` (init 00/00), bonus branch if either
    flag set -> message "NEXT BONUS TIME AT <threshold>" at `$26C6+`, threshold += $45,
    `$3087=$30`, mode stays 0; else mode 1 and scores PERSIST (cleared at next START via
    `$0612`). Best score `$04CA←$04C0, $04C9←$04C2, $04C8←$04C4` on greater (X=1 then 0).
  - Hits: BCD add via table `$11D5-$11DC` (`00,01,01,03,03,05,05,10`) indexed by target type
    `$3048+slot`; hit frame sets type->`08`, dir `$3051`->00, timer `$3057`=8->7, sfx `$3085`=$20,
    consumes the matching shot slot; row-band-based geometry (shot X irrelevant; `$1F5A` bucket).
    Explosion `08->09` (+7) `->0A` (+15) `->despawn` (+23; `$136D`); `0B` never persists;
    explosion record bytes `$305D-$307F` never written; visible starburst = target-cell glyph
    swap `$12E3`. `$3095-$309C` are a VBI shadow copy of `$D000-$D007`: a one-shot non-zero
    byte at `$3095+consumed-slot` on the hit frame (source unresolved [H]).
  - One-player fire-held reaches only BCD 49 at the first expiry (threshold 50) so the bonus
    does NOT trigger; the two-player recipe (SELECT + fire on BOTH ports) qualifies (P0 63).
    First-half `timer_end_return` "scores zero after return" check was vacuous (idle round).
- **Lead corrections to the subagents' work** (all applied in the files): step 1 —
  `$155F-$1572` is the reachable in-game tail of the `$153F` DLI handler (not orphan; range
  `$153F-$1573`), `$04C6` write sites `$0602/$0619/$0864/$09E2/$1121/$1128`, DLI dispatch is
  normal load-X-then-INC, `$3000` INC wording. Step 2 — see `docs/atari_states.md` §9.
- **Known gaps / open [H] (details in `docs/atari_states.md` §4):** source of the `$3095`
  hit-frame value; display path of the HUD "RELOAD" label; `$3089` semantics; exact frame the
  title rank line re-points (scroll-phase event); 1-frame attract animation shift from
  console-input timing; `0B` transient; state-0A glyph not discernible at 336×224;
  `play_explosion` was folded into `play_hits_score` (no separate scenario).
- **Stage 0 stays valid:** `docs/FEASIBILITY.md`, `tests/data/atari_profile_*.json`,
  `atari_raster_*.json`, previews in `shots/stage0/`; NES spike facts in PROGRESS.md.
- **Builder notes:** `seppia`/`qwen4-35b-a3b` subagents `s1-symbols`, `s1-states-a`,
  `s1-states-b` are inactive. No AltirraBridgeServer / Mesen / Gearboy running.
  `tools/atari_live.py` is unchanged since step 1 and is the shared helper module.

## Gate decisions (user, 2026-12-15)

- **G0: option A — default GBDK-2020 NES mapper, no per-frame raster kernel.** CHR-RAM and
  default mapper; moving-row fine-X/coarse variants pre-shifted into tiles/CHR, updated as
  dirty tiles; static palette/CHBASE bands baked into the four BG palettes/attributes
  (palette fit remains a G4 check). No MMC3, no timed kernel. Custom NMI/`crt0` optional.
- **G1: 0.8x fit accepted for gameplay art/sprites, fonts/text exempt.** Fonts/text ported
  1:1 and fitted into the 256-pixel-wide NES screen by layout/reflow; Stage 0 previews are
  not a text-layout reference.
- **Deferred:** widening the gameplay area with 1:1 sprites only after the user playtests
  and explicitly calls for it; do not implement it now.

## Next steps (stage order)

Stage 1 continues (steps 3-7 of `PORTING_PLAN.md`), in this order:
1. **Live traces (step 3):** per-frame game variables, display-list values, per-row
   DLI/palette/HSCROL/CHBASE events, PMG positions/shapes, collision latches. Goldens under
   `tests/data/`, screenshots under `shots/recon/`. Reuse the `Runner` helpers and boot/input
   recipes in `tools/atari_states.py` (`seg/press_consol/start_game/joy_hold_until_stable/
   shot/check`) — e.g. a new `tools/atari_trace.py` driven by frame-indexed input timelines;
   the inherited Keystone-Kapers `tools/atari_trace.py` recipe is not this game's.
2. **Subsystem RE + Python models (step 4):** flow/rules, spawn/progression, object
   tables/movement, collision, scoring/bonus/rank/reload, timer/two-player, scroll/animation,
   RNG; validate models against the step-3 traces.
3. **Asset extraction (step 5):** screens, both charsets, PMG shapes, colour tables, sound
   tables, message/rank strings into `assets/atari/extracted/`, plus the G1 additions:
   1:1 font extraction + 256-pixel text-fit design, complete fine-X/coarse tile/CHR variant
   counts for option A across all states/player indices/OPTION levels, static palette/
   attribute fit check (G4 evidence).
4. **Sound inventory (step 6):** each effect's POKEY registers writes, channel/priority,
   distortion/volume/timing, plus title music, from live **play** captures (not attract).
5. **`docs/ATARI_RE_SPEC.md` (step 7)** with every claim *verified* or *hypothesis*; then
   stop at **G2** (NES input mapping) and **G3** (POKEY RANDOM policy).
After Stage 1: Stage 2 scaffolding/build/tests, then Stage 3 display engine (option A).

## Open items

- Step 3 trace tool + goldens; step 4 models; step 5 asset extraction (incl. fonts, tile
  variant counts, palette fit); step 6 sound inventory; step 7 spec + G2/G3.
- Option A's pre-shifted tile/CHR workload still needs measured counts (Stage 1/3).
- 13 open questions in `docs/atari_symbols.md` §13 (collision latch semantics, `$15E4-$1997`
  data identity, `$054C-$054F` message/DL overlap, etc.) and the step-2 §4 unknowns above —
  answer in step 3/4 traces.
- Base builder spike palette visual test remains failed/unvalidated; CPU baseline only
  (G0 chose the no-kernel path).

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan (original) | `PORTING_PLAN.md` |
| Stage 1 address map (step 1) | `docs/atari_symbols.md`, `assets/atari/extracted/atari_symbols.json` |
| Stage 1 state captures (step 2) | `docs/atari_states.md`, `tools/atari_states.py`, `tests/data/atari_states.json`, `shots/recon/` |
| Anchor live check | `tools/atari_verify_anchor.py`, `tests/data/atari_anchor_verify.json`, `tools/atari_live.py` |
| Stage 0 report | `docs/FEASIBILITY.md` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| Stage 0 tools | `tools/atari_profile_stage0.py`, `atari_raster_trace.py`, `atari_raster_events.py`, `atari_capture_stage0.py`, `make_08_preview.py` |
| NES spike + probe | `tests/feasibility/`, `tests/verify_feasibility_spike.mjs` |
| Raw recon artifacts | `assets/atari/extracted/`, `assets/atari/runtime/boot/`, `docs/atari_disasm*.txt` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy process you started.
