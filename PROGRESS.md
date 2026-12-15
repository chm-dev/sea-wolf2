# PROGRESS — append-only history

History and rationale log. `HANDOFF.md` is the current state. Do not rewrite or reorder entries; append new ones at the end
(recipe in `HANDOFF.md` → "End of session"). Once this file is long, find an entry with
`Select-String -Path PROGRESS.md -Pattern '<title fragment>' -SimpleMatch` and read only that entry. Titles are stable; line numbers drift.

## Session log

### 2026-12-15 - Workspace prepared from the River Raid / Road Race / Keystone Kapers ports (branch `main`)

- Mirrored the workflow and rules of `C:\dev\AI\!ATARI_PORTS\river-raid-port`, `road-race` and `KetstoneKapers-port`: `AGENTS.md` (stable rules), `HANDOFF.md`, `PROGRESS.md`, `BUGS&FEATS.md`, `README.md`, `.gitignore`, and the directory skeleton (`src/`, `docs/`, `info/`, `tools/`, `tests/`, `assets/atari/`, `build/`, `roms/`, `shots/`, `archive/`, `readme/`).
- `info/` general knowledge: `LESSONS.md` rewritten as general lessons (AltirraBridge, Mesen, Gearboy, GBDK/SDCC, performance, sound) with game specifics kept only as labelled examples; `ALTIRRA_BRIDGE_NOTES.md`, `MESEN_MCP_NOTES.md`, `GBDK_BUILD_NOTES.md`, `GEARBOY_NOTES.md` copied from the Keystone Kapers workspace and adapted with a Seawolf II scope note; `info/README.md` index.
- `tools/`: copied generic tools from Keystone Kapers (`dump_xex.py`, `dis6502.py`, `disasm_stats.py`, `altirra_probe.py`, `atari_snapshot.py`, `atari_trace.py`, `patch_nes_header.py`); only the default XEX path, docstrings/examples and `atari_trace.py`'s warning were changed for Seawolf II. `tools/README.md` lists them and what was not copied yet.
- `tests/`: copied reusable MCP clients `tests/mcp_client.mjs` (Mesen) and `tests/gb/gearboy_client.mjs` (Gearboy); `mcp_client.mjs`'s `startGame()` is River Raid's recipe and must be re-derived.
- Inspected the XEX: 14,477 bytes, SHA-256 `70ab562278a5f3216961924775b1b7fa2b5e90eada204e3e645a05f8a3914603`; segment `$6380-$9C00` (14,465 bytes) + run vector `$02E0-$02E1` = `$6380`.
- `git init -b main`; nothing staged or committed (user commits).
- No game analysis, no plan, no code, no build, no tests. Next: planning session for the actual port (`PORTING_PLAN.md`).

### 2026-12-15 - Root cleanup: emulators moved under emulators/, Claude files removed

- Removed `CLAUDE.md` and `.claude/` (Claude is not used on this project).
- Moved `gearboy/` -> `emulators/gearboy/` and `MesenCE-MCP/` -> `emulators/MesenCE-MCP/`; `.gitignore` now ignores `emulators/`.
- Updated AGENTS/HANDOFF/README/info docs and the two copied MCP client header comments to the new paths. No game analysis, plan, code or ROMs changed.

### 2026-12-15 - NES port plan written; XEX, display and gameplay recon

- Wrote `PORTING_PLAN.md`: NES-only phase 1 (user), working decisions D1-D14, 7 stages, gates G0-G4, hardware mapping, verification, risks. No source, build, tests or ROMs yet; no commits.
- Recon with AltirraBridge: reconstructed the XEX relocator (copies $6400-$9BFF to $0400-$3BFF, entry $0600); relocated image saved in `assets/atari/extracted/`; linear disassembly in `docs/atari_disasm_0400.txt`.
- Display recon: 320x216 physical, 40x27 cells, 20 mode-4 rows (4 logical px/cell, 2 colour clocks each) + 4 mode-2 rows; charsets at $2000/$3800 switched by DLI; 13 DLIs/frame; selected mode-4 rows scroll via LMS pointer changes + HSCROL. Preliminary title/play tile counts (37/20 source cells, 41/27 after proposed 0.8x fit).
- Flow/logic recon: gameplay runs in the deferred VBI at $0965; foreground loop $0788 waits/presents. `$04C6` mode flag, START restarts play via $0612, $3087 BCD seconds 99->00 with bonus continuation, $04CD/$04CC $8F00-frame timeout; SELECT = last-player index, OPTION = level ADMIRAL/ENSIGN; left/right + fire only.
- Object/sound/RNG recon: 3 target slots + 8 shot/explosion slots; PMG players/missiles + DLI multiplex; GTIA collision latches read into $3095; 4 POKEY channels mapped (title 4 pure tones; shot/explosion noise; ch3 periodic noise; ch4 tone); POKEY RANDOM read at 4 spawn sites.
- CPU profile (play, 300 frames, no input): 8,960,400 cycles = 29,868/frame; 53.8% in the $078A/$078C frame poll; ~13,800/frame in VBI/DLI/game/sound.
- Raw artefacts under `assets/atari/runtime/boot/`; one survey subagent used; AltirraBridgeServer stopped.

### 2026-12-15 - Stage 0 executed (Qwen4 builder spike + lead verification)

- Ran Stage 0 of PORTING_PLAN.md on branch qwen4-test (no commits). Atari profiling
  now covers title, play_idle, play_sweep (600f), play_player1 (SELECT -> C7=1),
  bonus (forced score/timer into the real branch), timer_expiry and attract_return:
  29,868 cycles/frame total, 13 DLIs/frame, active work 13,774-15,026 cycles/frame
  after removing poll/title-music spin. Files: tools/atari_profile_stage0.py,
  tests/data/atari_profile_*.json.
- Per-frame raster trace (tools/atari_raster_trace.py) and event summary
  (tools/atari_raster_events.py) show palette/CHBASE static per mode and 8 HSCROL
  row-pairs scrolling. OS VBI restores COLBK=COLOR4 ($02C8=$36) and CHBASE=CHBAS
  ($02F4=$38). Data: tests/data/atari_raster_{play,title}.json, atari_raster_events.json.
- Captured title/dense-play/bonus shots and made 0.8x previews
  (tools/atari_capture_stage0.py, tools/make_08_preview.py; shots/stage0/).
- Local unsloth Qwen4 builder produced tests/feasibility/ base spike
  (build/feasibility/seawolf_spike.nes); lead fixed a branch-range asm error, ran
  Mesen and measured: NMI+vsync 1,073-1,077, per-line kernel 20,869, C sprite update
  3,354-3,657, free ~4.1-4.5k; palette writes at dots 221-243 ignored (visual test
  not validated). Lead then added tests/feasibility/scroll_only/ (X-only
  fine-scroll kernel mode 1: hit line 79, band 13,027, $2005 hblank dots 272-294,
  free ~11,990-12,320; mode 0 no kernel: free 25,040-25,346; fine-X tile rows
  verified 0 mismatch). Probe: tests/verify_feasibility_spike.mjs; data
  tests/data/nes_spike_probe*.json.
- Wrote docs/FEASIBILITY.md with G0 options (recommend default-mapper pre-shifted
  tiles/no-kernel A; MMC3 B needs approval; scroll-only C marginal; D not
  recommended) and G1 0.8x previews. HANDOFF rewritten. Stopped at G0/G1.
