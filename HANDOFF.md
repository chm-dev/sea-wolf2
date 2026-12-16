# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (remediation session 2, continued) · **Branch:** `qwen4-test` ·
**Phase: REMEDIATION in progress (user-directed). Verification policy: `docs/VERIFICATION_POLICY.md` (read it).**

## Where things stand

The user stopped the port: screen position off, input moves the screen offset, title never
disappears, gameplay wrong, sound off. G0-1 (NMI scroll restore) and G0-2 (play scene from a
settled frame) were fixed earlier (G0 session). This session: Atari ground truth re-captured,
display decode rewritten to the register model, scenes regenerated, row convention and HUD
layout fixed. **Real Mesen frames now show the title with hills/ships/text and the play screen
with hills, sea bands, boats and a legible SCORE/TIME HUD.**

### Done this session (all lead-verified, committed `808bfa5`..`0ffbfa0`, pushed)
- **Atari ground truth re-captured** on a fresh AltirraBridge server: 14/14 scenarios, 69/69
  checks, 18 screenshots hashed; 5 host validators all exit 0 (0 mismatches).
- **Display decode `tools/analyse_display.decode_frame`** rewritten to the register model
  (subagent `decode-fix`, lead-verified):
  - visible row `r` = display-list row `(r+1)%27` (row shift);
  - per-scanline colour state from `REG_SCHEDULE` (DLI start + handler WSYNC count; bands
    land at 18/26/34/45/82/130 — derived from `docs/atari_disasm_0400.txt` handlers);
  - mode-4 fetch uses the **line0** screen-code line for all 8 scanlines (not per-line);
  - decode vs live capture: **play 94.82% / title 92.12%** (was 86.07/77.01%).
- **Scene generator + runtime row convention** fixed to the visible rows (subagent
  `row-convention`): generator `text_rows`, `ENGINE_ROWS`, `HUD_CELLS`; runtime `nes_hud.c`
  HUD rows shifted; **rank/bonus text removed from the play screen** (the Atari play screen
  shows only the HUD; measured: dark text on play rows 24/25 only).
- **HUD layout** (subagent `hud-layout`): cell map now matches the Atari columns — labels on
  visible row 24 (SCORE cols 4-10, TIME 18-23), values on row 25 (P0 score 3-10, pips/RELOAD
  12-17, timer 19-22, P1 pips 25-30); mask == streamed == baked cells. 63 cells.
  NOTE: Atari HUD spans cols 3-38 but the NES nametable is 32 columns -> P1 SCORE label
  (31-37) and P1 score digits (31-38) cannot be shown 1:1 (only col 31 pad on-NT). Hard
  32-col limit, reported by the subagent — a G4-style scope question for the user.
- Build: **BUILD OK**, ROM 65,552 B, free RAM 685 B. Checks PASS: check_decode_structure,
  check_text_ink, check_scene_decode.
- Real-frame evidence: `shots/remediation/gate_title_fix2.png`, `gate_play_fix2.png`,
  `shots/lead_hud_play.png`, `shots/lead_hud_title.png`; side-by-sides
  `lead_probe_out/side_title_real.png`, `side_play_real.png`.

### Still broken / open (next steps in order)
1. **PM-colour objects are missing**: boats/sun/clouds use GTIA colours 0x9A/0x9C/0x9E/0xA0/
   0xA2/0xA4 that the playfield register model never produces — they are PM (player/missile)
   graphics, not playfield. Needs the PM/OAM path. (Subagent `decode-fix` scope boundary.)
2. **Colours washed** vs Atari (palette quantisation / G4 fit) — the NES palette look is
   pale/cyan where the Atari is rich orange/blue.
3. **HUD**: P1 32-col limit (above); bonus-message row implemented+masked but not
   live-captured (only streams while `gs_msg` is set — needs a bonus state capture).
4. **Sound**: untested against the user's ear; the "sound completely off" report stands.
5. **Gameplay / input**: not re-verified against the Atari traces (S4 gate).
6. **Verification policy gates** S2-S7 not re-run with the new real frames; negative controls
   not done.

## Session notes (2026-12-16, session 2 continued)

- **Subagents used (one at a time, qwen4-fast/Qwen4-35B-A3B xhigh):** `atari-regold` (ground
  truth, found the sandbox write denial), `decode-fix` (register-model decode),
  `row-convention` (generator/runtime visible-row convention), `hud-layout` (HUD cell map).
  Each report was re-verified by the lead (build, checks, real frames).
- **Sandbox write denial fixed**: Python children could not write workspace subdirectories
  under the old sandbox; ACL diagnostic added full control on `tests`/`tests\data`, then the
  user switched the session to **full access**. Backups under
  `%LOCALAPPDATA%\sea-wolf2-acl-reports\`.
- **AltirraBridge server**: PID 21700 still running as background job
  `pwsh-87116027c1364883` (token `C:\Users\chm2\AppData\Local\Temp\dsh-g8jCHX\altirra-bridge-21700.token`).
  Stop it at session end.
- **Mesen gate scripts**: `tests/lead_gate_shot.mjs <rom> <out.png> [settleMs] [port]` and
  `tests/lead_gate_play.mjs <out.png> [settleMs] [port]` (loads nothing; call the shot script
  first with the ROM, then the play script presses START). Mesen on your own port (9118 etc.)
  must be a **managed background job**; stop the PID you started.
- **Generator invocations**: `python tools/gen_nes_display.py play_idle 1 --name play
  --mask-engine-rows --emit-text`; `python tools/gen_nes_display.py title_attract 1 --name
  title`.
- Temp: `HANDOFF_NEXT_TMP.md` (next brief) — delete when done; `lead_probe_out/` holds the
  live dumps (ram/screen) + side-by-sides; `tools/lead_hud_map.py`, `tools/lead_*.py` are
  lead probes.

## Known traps (keep)

- A real Mesen screenshot is the gate: pause, check `frame=` stable, step one frame, then
  `mesen_take_screenshot {outputFile: absolute path}`. `mesen_get_tilemap_info` reports the
  emulator's scroll (was `(256,435)` pre-fix = off-screen; `(0,0)` after).
- Memory address spaces: `NesPaletteRam` 0x00-0x1F, `NesNametableRam` 0x000-0x7FF,
  `NesChrRam` 0x0000-0x1FFF, `NesSpriteRam` 0x00-0xFF. `mesen_read_memory` caps at 4096 B.
- Lua persistent-script globals are **not** shared between scripts.
- Atari capture: 336x224 screenshot; active 320x216 playfield = x 8..327, y 0..215
  (`compare_display.active_crop`); BK bands at 0/18/26/34/45/82/130.
- NES scene placement: Atari visible row r -> NES y 8+8r -> NT row r+1.

## Where to look

| Topic | File |
|---|---|
| Verification policy | `docs/VERIFICATION_POLICY.md` |
| Port plan | `PORTING_PLAN.md` |
| Atari RE spec | `docs/ATARI_RE_SPEC.md` |
| Atari models / traces / states | `docs/atari_models.md`, `docs/atari_traces.md`, `docs/atari_states.md` |
| Display decode | `tools/analyse_display.py` (`REG_SCHEDULE`, `_reg_table`, `decode_frame`) |
| Scene generator | `tools/gen_nes_display.py` (`ENGINE_ROWS`, `HUD_CELLS`, `resample`) |
| NES HUD | `src/nes/nes_hud.c` (`hud_row`/`hud_col`/`cell_tile`) |
| Real-frame evidence | `shots/remediation/gate_*`, `shots/lead_hud_*.png`, `lead_probe_out/side_*` |
| Lead probes | `tests/lead_*.mjs`, `tools/lead_*.py` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry, do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer / MesenCE-MCP / Gearboy you started. Commit and push
after each successful task (user, 2026-12-15), with docs updated in the same commit.
