# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 16:35 (remediation session 2, after the user playtest) ·
**Branch:** `qwen4-test` · **Phase: REMEDIATION (user-directed); verification policy
`docs/VERIFICATION_POLICY.md` (read it).** **Next-session deep-dive brief: `NEXT_SESSION.md`
— read it right after this file.**

## Where things stand

Title is closer to the original (user, 2026-12-16). The user's NEW playtest verdict (full
text in `BUGS&FEATS.md` → "USER PLAYTEST 2026-12-16" and `NEXT_SESSION.md`):
1. **Fonts are 1:1 but the text layout was never re-done for the 32-col NES screen** —
   title + subtitles run off the right edge (must be **centered**); `LEVEL: ADMIRAL` should
   move; HUD must be **squeezed/reorganised** to fit.
2. **The black sub is wrong** (inverted colours, weird outline; should be black).
3. **Gameplay is completely botched** (everything wrong) — gameplay code unchanged since the
   stop; the previous "gameplay wrong" report stands.

### Done this session (all lead-verified, commits `808bfa5`..`591c31c`, pushed)
- Atari ground truth re-captured (14/14 scenarios, 69/69 checks); 5 validators exit 0.
- Decode `tools/analyse_display.decode_frame` rewritten to the register model: visible row
  r <- DL row (r+1)%27; per-scanline colours from `REG_SCHEDULE` (WSYNC landings, bands at
  18/26/34/45/82/130); mode-4 line0 fetch (per-line REFUTED); live match play 94.42% /
  title 89.15% after the true colours.
- Generator + runtime row convention fixed to the visible rows; rank/bonus text not on the
  play screen (measured). HUD cell map = Atari columns (63 cells, mask == streamed).
- **Colour calibration** (`tools/lead_colour_probe.py`): CMAP from a live flat-screen probe;
  INIT from OS shadows $02C4-$02C8 (PF0 $2E sun, PF1 $0C cloud, PF2 $C4 hill, BK $36).
  Scenes regenerated, BUILD OK (ROM 65,552, free RAM 685), checks PASS.
- Real frames: `shots/remediation/gate_title_fix3.png`, `gate_play_fix3.png`,
  `shots/lead_hud_play.png`; side-by-sides `lead_probe_out/side_*`.
- `check_decode_structure.py` HILLS constant fixed to $C4.

### Still open (details + evidence in `NEXT_SESSION.md`; order = suggested)
1. **Text re-layout for 32 cols** (title centered, LEVEL/ADMIRAL moved, HUD squeezed) —
   gate G1 says text stays 1:1 but is fitted by layout/reflow; the generator `resample()`
   maps mode-2 rows 1:1 without re-layout and the title/HUD text is baked into the scene.
   Atari text spans cols 2-37 title / 3-37 HUD; the NES nametable is 32 cols.
2. **Colour residuals / the black sub** (rows 20-23): the boat rows carry per-line glyph data
   (B5-B7 ripples, B8-BD hull) but per-line fetch is refuted (86.08% vs line0 93.57%); the
   black `$00` hull matches no register → controlled Altirra experiment needed. Also rows
   7-11 targets, rows 1-2 clouds, rows 24-25 text colour ($00 vs $90).
   Verified: COLPM0-3=$2A gold, HPOSP $303B-$303E=40 48 C0 C8, missiles 0; gold ship y181-190
   x192-255 = PMG player (shape $3620).
3. **Gameplay deep-dive** vs the Atari models/goldens + a real-input Mesen session (S4).
4. Sound (untested against the ear), gates S2-S7 with negative controls, user playtest.

### Session notes (for the next lead)
- **Subagents (one at a time, qwen4-fast/Qwen4-35B-A3B xhigh):** `atari-regold`, `decode-fix`,
  `row-convention`, `hud-layout`, `colours-objects` (stopped mid-task, report arrived after;
  lead verified: per-line fetch refuted). Each report was re-verified by the lead.
- **Sandbox**: the session is full access now; earlier subdirectory write denials were fixed
  by the ACL diagnostic (backups in `%LOCALAPPDATA%\sea-wolf2-acl-reports\`).
- **AltirraBridge**: PID 21700 was stopped at session end (2026-12-16 16:40); start a fresh
  server next session (managed background job; `info/ALTIRRA_BRIDGE_NOTES.md`).
- **Mesen gate scripts**: `tests/lead_gate_shot.mjs <rom> <out.png> [settleMs] [port]` (load
  ROM, pause, step, screenshot) then `tests/lead_gate_play.mjs <out.png> [settleMs] [port]`
  (presses START). Own port (9118 etc.), managed background job, stop the PID you started.
- **Generator invocations**: `python tools/gen_nes_display.py play_idle 1 --name play
  --mask-engine-rows --emit-text`; `python tools/gen_nes_display.py title_attract 1 --name
  title`. Build: `./build.ps1`.
- Live dumps: `lead_probe_out/ram_play.bin`, `ram_title.bin`, `screen_*.png` (produced by
  `tools/lead_play_probe.py <outdir>`); probes `tools/lead_*.py`, `tools/lead_hud_map.py`.

## Known traps (keep)

- A real Mesen screenshot is the gate: pause, check `frame=` stable, step one frame, then
  `mesen_take_screenshot {outputFile: absolute path}`. `mesen_get_tilemap_info` reports the
  emulator's scroll (was `(256,435)` pre-fix = off-screen; `(0,0)` after).
- Memory address spaces: `NesPaletteRam` 0x00-0x1F, `NesNametableRam` 0x000-0x7FF,
  `NesChrRam` 0x0000-0x1FFF, `NesSpriteRam` 0x00-0xFF. `mesen_read_memory` caps at 4096 B.
- Lua persistent-script globals are **not** shared between scripts.
- Atari capture: 336x224 screenshot; active 320x216 = x 8..327, y 0..215; BK bands at
  0/18/26/34/45/82/130.
- NES scene placement: Atari visible row r -> NES y 8+8r -> NT row r+1. Text rows 1:1
  (gate G1); picture rows 0.8x horizontal.

## Where to look

| Topic | File |
|---|---|
| Next-session deep-dive brief | `NEXT_SESSION.md` |
| Verification policy | `docs/VERIFICATION_POLICY.md` |
| Port plan | `PORTING_PLAN.md` |
| Atari RE spec / models / traces / states | `docs/ATARI_RE_SPEC.md`, `docs/atari_models.md`, `docs/atari_traces.md`, `docs/atari_states.md` |
| Display decode | `tools/analyse_display.py` (`REG_SCHEDULE`, `_reg_table`, `decode_frame`) |
| Scene generator | `tools/gen_nes_display.py` (`ENGINE_ROWS`, `HUD_CELLS`, `resample`) |
| NES HUD | `src/nes/nes_hud.c` (`hud_row`/`hud_col`/`cell_tile`) |
| Real-frame evidence | `shots/remediation/gate_*`, `shots/lead_hud_*.png`, `lead_probe_out/side_*` |
| Lead probes | `tests/lead_*.mjs`, `tools/lead_*.py` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry, do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer / MesenCE-MCP / Gearboy you started. Commit and push
after each successful task (user, 2026-12-15), with docs updated in the same commit.
