# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (remediation session 2) · **Branch:** `qwen4-test` ·
**Phase: REMEDIATION in progress (user-directed). Verification policy: `docs/VERIFICATION_POLICY.md` (read it).**

## Where things stand

The user stopped the port: screen position off, input moves the screen offset, title never
disappears, gameplay wrong, sound off; the Atari ground truth was doubted too. G0-1 (NMI
scroll restore -> title renders) and G0-2 (play scene from a settled frame) were fixed in the
previous session. This session re-ran the Atari ground truth and re-diagnosed the display
decode against the live Atari.

### Atari ground truth — RE-CAPTURED (fresh server, 2026-12-16)
- `python tools/atari_states.py --scenario all --token <token> --no-quit`: **14/14 scenarios,
  69/69 checks passed, exit 0**; `tests/data/atari_states.json` rewritten (generated
  2026-12-16T12:38Z, same XEX sha), 18 screenshots hashed + verified. Committed.
- All 5 host validators re-run by the lead (verified): `spawn / collision / movement / flow /
  sound_validate.py` all **exit 0, 0 mismatches** (463,260 / 2,007,460 / 2,123,718 / 1,542,240 /
  88,284 bytes). The model logic is consistent with the recorded traces — the problem is the
  **display model**, not the gameplay logic.

### Display decode — root causes found against the live capture (lead, verified)
Live capture method: `tools/lead_play_probe.py <outdir>` (fresh server: boot -> START -> +5
frames; dumps full RAM + screenshot). Live RAM dump = `lead_probe_out/ram_play.bin`,
`lead_probe_out/screen_play.png` (and `*_title`). Three findings, each measured against the
336x224 -> 320x216 active crop (x 8..327, y 0..215):

1. **Visible row = DL row + 1.** Decoding visible row `r` from display-list row `r+1` raises
   the play-frame match 86.07% -> **93.17%** (title 77.01% -> 87.19%). The boats/submarine/
   hills appear in the correct places once the row is shifted (see `tools/lead_live_test.py`,
   `tools/lead_check_shift.py` and `lead_probe_out/dec2_*`). The current
   `analyse_display.decode_frame` uses the unshifted row.
2. **Colour-register landing lines are not uniform.** Visible band boundaries (play crop):
   0x36 at y0, 0x38 at 18, 0x3A at 26, 0x3C at 34, 0x94 at **45**, 0x96 at 82, 0x98 at 130.
   `tests/data/atari_raster_events.json` DLI lines: 24, 32, 40, 48, 88, 136. Most land at
   `DLI line - 6`, but the 0x94 write lands at 48-3 because handler `$1453` executes several
   `WSYNC` (`STA $D40A`) before `STA COLBK` (`$148F`). So each register's visible landing =
   DLI start + the WSYNC count in its handler (derive from `docs/atari_disasm_0400.txt`).
3. **Register-key names**: the event table writes `COLPF0/1/2`, the decoder looks up `PF0/1/2`
   — a naive test using the table's keys silently drops the playfield colours.

Per-row index -> colour fit on the shifted decode: rows 6-17 are 100% uniform water colours;
rows 3,4,5,10,16,20-23 have a *mid-row* band switch (the same 2-bit index maps to two colours
because the DLI lands inside the row). So the correct model is the per-line register model
with the WSYNC landing + row shift — not the calibrated `M4PAL` table (`analyse_display.py`).

### Still broken / open
- **Rewrite `tools/analyse_display.decode_frame`** to the register model with (1) row shift,
  (2) per-handler WSYNC landing, (3) proper `PF/BK` keys; verify against a live capture
  (`lead_probe_out`) pixel-for-pixel, then regenerate scenes (`gen_nes_display.py`) and
  rebuild NES; real-frame S3 gate.
- **HUD text at play is garbled** in the real frame (left column) — HUD glyph base/chr layout
  after the play-scene regeneration needs a look.
- **Sound**: untested against the user's ear; the "sound completely off" report stands.
- **Gameplay / input**: not re-verified against the Atari traces.

## Session notes (2026-12-16, session 2)

- **Subagent `atari-regold`** (qwen4-fast/Qwen4-35B-A3B): re-ran the state capture — failed on
  screenshot writes (see below); re-ran the 5 validators (all PASS, verified by lead).
- **Sandbox write denial (fixed):** Python children could not write workspace subdirectories
  under the old sandbox; the ACL diagnostic (`diagnose-windows-sandbox-acl`) added full control
  to `tests` and `tests\data`; the user then switched the session to full access, after which
  the capture wrote fine. All changes backed up under
  `%LOCALAPPDATA%\sea-wolf2-acl-reports\` (rollback commands printed there). Now unneeded.
- **AltirraBridge server**: PID 21700 is still running as background job
  `pwsh-87116027c1364883` (token `C:\Users\chm2\AppData\Local\Temp\dsh-g8jCHX\altirra-bridge-21700.token`).
  Stop it at session end. `--no-quit` was used so it survived.
- Fresh AltirraBridge setup must be a **managed background job** (a plain Start-Process dies
  when the launching shell exits).

## Next steps (in order)

1. **Rewrite the display decode** (row shift, WSYNC landing, PF/BK keys), verify pixel-exact
   against the live capture for title + play. Judge by the side-by-side image, not a number.
2. **HUD glyph layout** after the play-scene regeneration.
3. Rebuild the NES gates per `docs/VERIFICATION_POLICY.md`: S2 scaffold, S3 display gate
   (real frame vs Atari), S4 gameplay (scripted real input vs Atari trace), S5 flow, S6 sound,
   S7 polish — with negative controls.
4. User playtest.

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
- **Atari capture**: 336x224 screenshot; the active 320x216 playfield is x 8..327, y 0..215
  (`compare_display.active_crop`); colours: BK bands at 0/18/26/34/45/82/130.

## Where to look

| Topic | File |
|---|---|
| Verification policy | `docs/VERIFICATION_POLICY.md` |
| Port plan | `PORTING_PLAN.md` |
| Atari RE spec | `docs/ATARI_RE_SPEC.md` |
| Atari models / traces / states | `docs/atari_models.md`, `docs/atari_traces.md`, `docs/atari_states.md` |
| Display decode tool (to rewrite) | `tools/analyse_display.py`, `tools/gen_nes_display.py`, `tools/atari_dlkit.py` |
| Lead live-capture probe | `tools/lead_play_probe.py`, `lead_probe_out/` |
| Real-frame gate evidence | `shots/remediation/` |
| Lead probes | `tests/lead_*.mjs`, `tools/lead_offline_render.py` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry, do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer / MesenCE-MCP / Gearboy you started. Commit and push
after each successful task (user, 2026-12-15), with docs updated in the same commit.
