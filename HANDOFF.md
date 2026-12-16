# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 20:15 (remediation session 2, continued) ·
**Branch:** `qwen4-test` · **Phase: REMEDIATION (user-directed); verification policy
`docs/VERIFICATION_POLICY.md` (read it).** **NEXT TASK: `NEXT_SESSION.md` §0 (user, 2026-12-16
20:05): title water palette + dynamic title - BEFORE gameplay. §1-§2 are DONE; §3 gameplay
remains after §0.**

## Where things stand

DONE and verified on REAL Mesen frames (user playtest still pending):

- **Title text re-layout** (user: centre what was there, move LEVEL, keep the art):
  SEAWOLF II 7-23, LEVEL: 0-5, ADMIRAL 0-6, HIGH/SCORE:/000000 25-30, EPYX 8-23,
  BALLY/MIDWAY 4-27 (`shots/remediation/gate_title_v8.png`). Baked 8x8 block copy in
  `tools/gen_nes_display.py` (TITLE_LAYOUT + layout_title_rows).
- **HUD squeezed/reorganised for 32 cols** and streamed on BOTH scenes: row 24
  [SCORE] 0-6, [TIME] 13-18 (centred), [SCORE] 25-31 (right edge); row 25 scores 0-7 / 24-31,
  pips 8-13 / 18-23, timer 15-16. Black/navy titles + digits (`gate_title_v8.png`,
  `gate_play_v8.png`). `nes_hud.c` HUD_CELLS 73 cells, `hud_gt_base` set at boot and on every
  scene switch; `mask_engine_cells` flattens whole HUD rows (title+play).
- **Black (left) submarine** (`shots/remediation/gate_title_v9.png`, `gate_play_v9.png`):
  ANTIC mode 4 is a FIVE-colour character mode - screen-code bit 7 switches the `11` pixel
  pattern from PF2 ($2A gold) to the fifth colour PF3=COLPF3 ($D019, never written by the
  game; OS VBI loads `$02C7`=$00). The sub art ($B8-$C0) is drawn with those codes; bit 7
  does NOT complement the pixel bits. Decoder fix in `tools/analyse_display.py` (mode-4 map
  BK/PF0/PF1/PF3 when bit 7 set; INIT gets `PF3: 0x00`), plus palette packing fix in
  `tools/gen_nes_display.py` (engine palette top2 excludes ink 13; reserved engine palettes
  are eligible for cells the picture cover cannot complete). Verified live: GRACTL=0 leaves
  the sub unchanged (playfield, not PMG); capture colours 00/04/24/98, no 2A; per-scanline
  GTIA walk COLPF3=00 always.
- State: 12 modified files, generator flags for BOTH scenes:
  `python tools/gen_nes_display.py title_attract 1 --name title --mask-engine-rows --emit-text`
  and `python tools/gen_nes_display.py play_idle 1 --name play --mask-engine-rows --emit-text`.
  gt_base title 133 / play 68; unique tiles 182 / 117; tile_conflicts 34 / 54; free RAM 664;
  ROM 65,552 B; SHA-256 `05CF6F972B5BE37C5CDC5BB5FA250C60A8DB54E736DCFDD31608F1A22F735BF2`.
  Checks green: check_decode_structure, check_text_ink, check_scene_decode, port_parity
  (340 frames, 0 mismatches), `./build.ps1` BUILD OK.

Open (next task, in order):

1. **Title water palette + dynamic title** - user request 2026-12-16 20:05, info gathered in
   `NEXT_SESSION.md` §0 (not fixed yet). Summary:
   - **Palette**: NES renders palette index 0 as the universal backdrop $3F00, but the generator
     puts per-cell colours at entry 0 (title palettes p1 `[24,23,17,17]`, p2 `[11,23,38,16]`),
     so the flat 0x36 sky band and the green hills show as backdrop sea in the real frame; the
     0x96/0x98 water bands both map to NES 17 and the 3-step Atari water gradient (0x94/0x96/
     0x98 = (0,72,157)/(0,110,197)/(42,136,224)) collapses. `render_scene.py` models entry 0
     wrongly too. Also the Atari->NES nearest-colour table (`NES_PAL`) is not Mesen's palette.
     Next session: fix the cover to entry 0 = backdrop (1 backdrop + 4x3 = 13 colours), pick 3
     water blues measured in Mesen, regenerate.
   - **Animation**: Atari title moves only the three top row-pairs (visible rows 6-7, 8-9,
     10-11 = y 48..95, the surface boats + wave/ripple art). Counters `$3008[0..2]` cycle every
     2 frames; rows 6-9 scroll LEFT ~1 px/frame (LMS +1 at counter wrap), rows 10-11 scroll
     RIGHT (LMS -1). Everything else (text, lower sea, player boats) is static. NES title is a
     static bake with no scroll strips (`GD_TITLE_SCROLL_VARIANTS 0`); the play scene's
     pre-shifted strip mechanism is the model to copy.
2. **Gameplay deep-dive** - `NEXT_SESSION.md` §3. User: "everything about gameplay is wrong".
   Gameplay code untouched since 3d2f9a9. Real-input Mesen session vs Atari trace at the same
   frames (position, shots, hits, score, timer) is the gate; the old RAM-only suite is not.
3. Remaining display residual (not needed for the sub): the GTIA player/missile overlay on the
   surface-boat rows is not decoded (4 players, HPOSP `$303B-$303E`, SIZEP=0, shapes
   `$341C/$351C/$3620/$3720`, COLPM `0C/0C/0E/0E` -> `2A` at DLI2; live on/off diff ~500 px in
   title rows 13-92). Title and play scenes are generated from the playfield only.
4. Sound listen pass (docs/STAGE6_SOUND.md §6), gates S2-S7, user playtest/confirmation.

### Session notes for the next lead
- **Subagents: user rule 2026-12-16 20:05 - the main orchestrator should spawn DEEPSEEK
  subagents, up to 3 (not qwen4).** This supersedes the old qwen4 rule for the next session.
  In the 19:45 session `list_subagent_models` only authorized `qwen4-fast` (`opencode-go` was
  rejected), so check the DeepSeek subagent route/config first (session model is
  `opencode-go/deepseek-v4.1-flash`); if unavailable, report to the user rather than silently
  using qwen4. Give each a self-contained brief; verify their claims.
- Validation fence: never trust a frame without the claimed source state - regenerate, check
  hashes/timestamps, `./build.ps1` BUILD OK, then real Mesen frame (pause, frame stable, step
  one frame, `mesen_take_screenshot`).
- Mesen MCP: `lead_probe_out/nes_shot.mjs <port> <outPng> [title|play]` (own port, managed
  background job, stop your PID). Flags in AGENTS.md.
- Atari live: AltirraBridgeServer `--bridge=tcp:127.0.0.1:6502`, token
  `%TEMP%\altirra-bridge-<pid>.token`; `a.antic()` gives beam_y/beam_x, `a.pmg()` gives the
  decoded P/M state, `a.hwstate()`, `a.screenshot()`. `al.boot(a)` from `tools/atari_live.py`.
  Visible y = beam_y - 16; sample mid-line (beam_x ~90) because DLIs write mid-scanline.
  DLI5/DLI8 call the `$1594` WSYNC shim whose count depends on `$14`, so BK band landings can
  vary by ~1 line between frames - the decode's REG_SCHEDULE is the static trace model.
- Mesen reads: `mesen_read_memory` memoryType `NesPpuMemory` addresses `0x2000..` for the
  nametable, `0x23C0` attrs, `0x3F00` palette; `NesPaletteRam`/`NesNametableRam` gave zeros
  for this build (use NesPpuMemory). `mesen_get_tilemap_tile_info {x,y,cpuType:'Nes'}` shows
  tile + palette + map address per pixel; `mesen_get_tilemap_info` shows scroll (title = 0,0);
  `mesen_get_palette {cpuType:'Nes'}` prints the 32 current palette entries' resolved RGB.
- **NES PPU rule the generator violates (found 2026-12-16):** BG palette index 0 ALWAYS shows
  the universal backdrop `$3F00`; a palette's own entry 0 is not displayed. The generator's
  cover puts cell colours at entry 0 -> real-frame title loses the 0x36 sky band and the green
  hills. `tools/render_scene.py` also uses `pram[p*4+ci]` for ci=0 (wrong) -> static renders
  lie. Fix is part of NEXT_SESSION §0A. The Atari->NES nearest-colour table (`NES_PAL`) is
  also not Mesen's palette (e.g. NES 0x18: Mesen (107,109,0) vs NES_PAL (172,124,0)).
- No lead-started emulators at session end (Mesen 9116/9117 and AltirraBridge 18200/23004 were
  stopped). An Altirra GUI (PID 18688, started from explorer) is still open - not the lead's;
  leave it.

## Known traps (keep)

- A real Mesen screenshot is the gate: pause, check `frame=` stable, step one frame, then
  `mesen_take_screenshot {outputFile: absolute path}`.
- Memory address spaces: `NesPaletteRam` 0x00-0x1F, `NesNametableRam` 0x000-0x7FF,
  `NesChrRam` 0x0000-0x1FFF, `NesSpriteRam` 0x00-0xFF.
- NES scene placement: Atari visible row r -> NES y 8+8r -> NT row r+1. Text rows 1:1
  (gate G1); picture rows 0.8x horizontal.
- The title's text is BAKED (re-laid-out in the generator); the HUD text rows ARE streamed at
  runtime by nes_hud.c on title and play (whole HUD rows masked in the scene). Don't re-add
  baked HUD text.
- GTIA register map used here (live-verified): COLPM0-3 `$D012-$D015`, COLPF0-3 `$D016-$D019`,
  COLBK `$D01A`, PRIOR `$D01B`, GRACTL `$D01D`, HITCLR `$D01E`, CONSOL `$D01F`.
- ANTIC mode 4: 2-bit glyph pixels; code bit 7 = fifth colour (pattern `11` -> PF3), NOT a
  pixel complement. Mode 2 bit 7 IS inverse. `mode4_pixel()` returns (ci, bit7); the colour
  map lives in `analyse_display.decode_frame`.

## Where to look

| Topic | File |
|---|---|
| Next-session deep-dive brief | `NEXT_SESSION.md` (only §3 open) |
| Verification policy | `docs/VERIFICATION_POLICY.md` |
| Atari RE spec / models / traces / states | `docs/ATARI_RE_SPEC.md`, `docs/atari_models.md`, `docs/atari_traces.md`, `docs/atari_states.md` |
| Scene generator | `tools/gen_nes_display.py` (TITLE_LAYOUT, HUD_CELLS, palette engine) |
| Decode model | `tools/analyse_display.py` (mode-4 fifth colour, REG_SCHEDULE) |
| NES HUD | `src/nes/nes_hud.c` |
| Real-frame evidence | `shots/remediation/gate_title_v9.png`, `gate_play_v9.png` (+ v8) |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry, do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer / MesenCE-MCP / Gearboy you started. Commit and push
after each successful task (user, 2026-12-15), with docs updated in the same commit.
