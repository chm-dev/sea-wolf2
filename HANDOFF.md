# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (remediation, G0) · **Branch:** `qwen4-test`, commits pushed ·
**Phase: REMEDIATION in progress (user-directed). Verification policy: `docs/VERIFICATION_POLICY.md` (read it).**

## Where things stand (after this session's findings)

The user stopped the port: screen position off, input moves the screen offset, title never
disappears, gameplay wrong, sound off; the Atari ground truth was doubted too. This session
re-opened the ROM in **Mesen with real screenshots** (the old "screenshot path is broken"
claim was false — it showed the true frame: a flat blue field).

### Defect G0-1 (FIXED this session): no PPU scroll restore -> flat blue screen
- Real Mesen frame of the stopped ROM = uniform blue; PPU memory (nametable/CHR/palette)
  held the full title scene (checked: live NT == `gd_title_map`, CHR at `$1000` ==
  `gd_title_chr`, palette == `gd_title_pal`).
- **Root cause:** the hand-written NMI (`src/nes/nes_nmi.s`) writes PPUADDR (`$2006`) for
  every HUD tile and every upload-plan chunk and **never restores the scroll/address latch**
  (`$2006`/`$2005`) before returning. The PPU copies `t` into `v` at the pre-render line, so
  each frame renders from the last VRAM address (palette `$3F00` etc.) -> one backdrop
  colour; every later PPU write shifted the screen (user's "input moves the offset").
- **Proof:** after pausing, writing `$2005/$2005/$2006/$2006` = 0 via Lua, the title rendered
  (`shots/remediation/scroll_reset.png`).
- **Fix:** end of `L_no_oam`/`L_step` path in `nes_nmi.s` now writes `$2006,0 $2006,0 $2005,0
  $2005,0` every vblank (scroll 0,0, nametable 0). Rebuilt: real frame shows the title
  (`shots/remediation/fixed_title.png`), scroll reported `(0,0)`.

### Defect G0-2 (FIXED this session): play scene generated from a transitional frame
- Generated play scene (`gd_play_*`, from `play_idle f0`) **was the title picture** (SEAWOLF
  II art): frame 0 of the `play_idle` trace still has the title display-list page (live DL
  rows 13-20 = mode2); the DL flips at frame 1.
- Fix: regenerated `tools/gen_nes_display.py play_idle 1 --name play --mask-engine-rows`
  (`shots/remediation/v3_02_after_start.png` now has the play layout). Real play frame still
  sparse: the decode **does not produce boats/submarine/sun/clouds** (known display-model
  gap: 84-87% "match" while the art is absent — see `cmp_play_f1.png`).

### Still broken / open (the remediation plan)
- **Atari display decode is incomplete** (the largest open item; user doubted it, and this
  session confirmed it): play decode vs `shots/recon/atari_play_idle.png` misses the boats,
  submarine, clouds, sun, and the hills are flat (see `shots/remediation/cmp_play_f0/f1.png`).
  The title decode is closer but still partial.
- **HUD text at play is garbled** in the real frame (left column) — HUD glyph base/chr
  layout after the regeneration needs a look.
- **Sound**: untested against the user's ear; the "sound completely off" report stands.
- **Gameplay / input**: not re-verified against the Atari traces.
- The Atari state captures / models were **not** re-run on a fresh AltirraBridgeServer yet.

## Session notes (2026-12-16, for the next session)

- **Subagents:** the session's recorded model allowlist was from the old profile (before
  `qwen4-fast` was added at 12:48); both `qwen4-fast` routes were rejected ("not allowed for
  this Session") and `list_subagent_models` showed "(no LLM providers)". The user chose to
  start a **fresh session**; the new session picks up the `qwen4-fast/Qwen4-35B-A3B`
  allowlist (`reasoning_effort: "xhigh"`, one at a time). No subagent work was completed this
  session; `decode-diag` failed immediately and left nothing.
- **Atari validators re-run by the lead (existing goldens):** `spawn/collision/movement/flow/
  sound_validate.py` all exit 0 (0 mismatches over 2,007,460 / 2,123,718 / 1,542,240 bytes
  etc.) — the **model logic is consistent with the recorded traces**; the problem is the
  display model, not the gameplay logic.
- **Fresh AltirraBridgeServer re-run:** `title_attract` re-captured OK on a fresh server
  (4/4 checks, manifest rewritten for that scenario). The **full `atari_states.py --scenario
  all`** re-run was started on that server (background job `pwsh-3a5c8d9f164e44f2`, python PID
  22260) and was **still running at session end** — re-run it in the next session
  (`python tools/atari_states.py --scenario all --token <new token> --no-quit`). Server PID
  16880 / token `%TEMP%\altirra-bridge-16880.token`; check whether still alive, else start a
  fresh one.
- New lead tools committed: `tests/lead_*.mjs`, `tools/lead_offline_render.py`
  (`shots/remediation/` holds the gate evidence images).

## Next steps (in order)

1. **Re-derive the display decode against real Atari captures** (`shots/recon/atari_*.png`)
   until the decode reproduces title and play pixel-by-pixel (boats/sub/sun/clouds/colours).
   Note the current `compare_display.py` can report 84-87% while the art is missing — judge
   by the side-by-side image, not the number.
2. **HUD glyph layout** after the play-scene regeneration.
3. **Atari ground truth re-run** (14 scenarios + 5 validators on a fresh AltirraBridgeServer).
4. Rebuild the NES gates per `docs/VERIFICATION_POLICY.md`: S3 display gate (real frame vs
   Atari), S4 gameplay (scripted real input vs Atari trace), S5 flow, S6 sound, S7 polish.
5. User playtest.

## Known traps (keep)

- A real Mesen screenshot is the gate: pause, check `frame=` stable, step one frame, then
  `mesen_take_screenshot {outputFile: absolute path}`. `mesen_get_tilemap_info` reports the
  emulator's scroll (was `(256,435)` pre-fix = off-screen; `(0,0)` after).
- Memory address spaces: `NesPaletteRam` 0x00-0x1F, `NesNametableRam` 0x000-0x7FF,
  `NesChrRam` 0x0000-0x1FFF, `NesSpriteRam` 0x00-0xFF. `mesen_read_memory` caps at 4096 B
  (dump the second CHR half via Lua).
- Lua persistent-script globals are **not** shared between scripts.
- The emulator's `--mcpserver` screenshot returns the true frame (the stage-7 live PNGs had
  the same hash as pre-fix flat blue — the tool was never broken).

## Where to look

| Topic | File |
|---|---|
| Verification policy | `docs/VERIFICATION_POLICY.md` |
| Port plan | `PORTING_PLAN.md` |
| Atari RE spec | `docs/ATARI_RE_SPEC.md` |
| Atari models / traces / states | `docs/atari_models.md`, `docs/atari_traces.md`, `docs/atari_states.md` |
| Display decode tool (suspect) | `tools/analyse_display.py`, `tools/gen_nes_display.py`, `tools/atari_dlkit.py` |
| Real-frame gate evidence (this session) | `shots/remediation/` |
| Lead probes used this session | `tests/lead_*.mjs`, `tools/lead_offline_render.py` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry, do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer / MesenCE-MCP / Gearboy you started. Commit and push
after each successful task (user, 2026-12-15), with docs updated in the same commit.
