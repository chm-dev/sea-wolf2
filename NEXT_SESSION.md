# NEXT SESSION — deep-dive brief (written 2026-12-16 16:30 by the lead)

Read this FIRST, then `AGENTS.md`, `HANDOFF.md`, `docs/VERIFICATION_POLICY.md`,
`BUGS&FEATS.md` → "USER PLAYTEST 2026-12-16".

The user ran the latest ROM (`roms/seawolf2.nes`, built from commit `591c31c`, 65,552 B) in
Mesen and gave a new verdict. The title is closer to the original; these findings are OPEN:

## The user's playtest verdict (2026-12-16, after the display fixes)

1. **Fonts are 1:1 (gate G1) but the text layout was never re-done for the 32-column NES
   screen. Title and HUD are shifted right and run off the screen.**
   - "Title and subtitles should be centered."
   - "Level: Admiral should be moved somewhere else."
   - "HUD needs to be squeezed and reorganized to fit into the screen as it also is shifted
     to the right and outside the screen."
   Measured (lead, from the live Atari captures): the title text spans Atari columns 2-37
   (rows 12-17), the HUD spans columns 3-37 (rows 24-25). The NES nametable is **32 columns**
   (256 px), so 1:1 text at cols 32-39 is cut off: the right "SCORE" label, the P1 score
   digits, the end of "(C)(P) 1983 BALLY/MIDWAY" / "HIGH SCORE". The generator `resample()`
   (`tools/gen_nes_display.py`) maps mode-2 rows 1:1 (`sx = x`) without any re-layout, and the
   title/HUD text is mostly baked into the scene (only the HUD is streamed by `nes_hud.c`).
   This needs a **re-layout design**: centre the title/subtitle rows (SEAWOLF II, the two
   copyright lines, HIGH SCORE block), put LEVEL/ADMIRAL in a place that fits, and squeeze/
   reorganise the HUD so every label/digit is on the 32-col grid (e.g. compact the three
   labels SCORE | TIME | SCORE and the value row; the P1 column can go below or beside).
   Gate G1 says text must stay 1:1 (not resampled) and be fitted by layout/reflow — this is
   exactly that reflow.
   Real frames: `shots/remediation/gate_title_fix3.png`, `gate_play_fix3.png` (256x240, scene
   at y=8). Reference: `shots/recon/atari_title_attract.png`, `atari_play_idle.png` (320x216
   crop x 8..327), live dumps `lead_probe_out/screen_*.png`.
2. **The black (left) submarine is the wrong drawing: inverted colours and a weird outline;
   it should be black.** In the Atari capture the sub hull is black `#000000` with grey
   `#3E3C3F` and brown `#653D00` trim; in the NES frame it renders as a black box with gold
   edges (inverted look). The sub is drawn by the playfield (glyphs in the boat rows), and its
   black colour `$00` matches no register in the current `REG_SCHEDULE` (see HANDOFF
   "Colour/object residuals" — the `$00` hull is unexplained). This is the same decode
   residual: rows 20-23 mis-colour (model BK/0x98 where the capture is black/gold/grey).
3. **Gameplay is completely botched — everything is wrong about it.** The user's verdict.
   `src/game.c` / `src/objects.c` have NOT changed since the stop commit (3d2f9a9). The stop
   report listed "gameplay, input wrong". The previous automated gameplay suite
   (`tests/nes_gameplay.mjs`, 21/21 when last run before the display changes) checked RAM
   state only, never the real frame/visible behaviour — per case, do not trust it.

## How to run this session (the user's standing rules)

- The lead (DeepSeek) is the ORCHESTRATOR: deep-dive/analyse yourself, then **delegate the
  build/fix work to the builder subagent** (`subagent` with provider `qwen4-fast`, model
  `Qwen4-35B-A3B`, `reasoning_effort: "xhigh"`), **one at a time**. Verify every outcome
  yourself (re-run the commands, look at the real frames). A subagent report is a claim.
- Subagents inherit full access (the session is danger-full-access). Give each a self-
  contained brief: read AGENTS/HANDOFF/VERIFICATION_POLICY + this file; exact scope and
  non-goals; deliverable file paths; how the result will be verified (real tool output,
  tests, addresses/traces — not assertions); "do not guess, mark each claim verified or
  hypothesis"; don't edit HANDOFF/PROGRESS/AGENTS/PORTING_PLAN unless the brief says so;
  no git commit/add; stop any emulator/server they started; clean temp files. Temp files
  under `lead_probe_out/` (git-ignored).
- **Verification policy** controls: a real Mesen frame (pause, check frame stable, step one
  frame, `mesen_take_screenshot {outputFile}`) vs the Atari reference at the same state: a
  side-by-side image the lead opens + pixel diff; negative control; no self-validating
  composites. The user runs playtests; the lead does not claim gameplay feel.
- Gate scripts: `tests/lead_gate_shot.mjs <rom> <out.png> [settleMs] [port]` (loads ROM,
  pause, step, screenshot), `tests/lead_gate_play.mjs <out.png> [settleMs] [port]` (presses
  START). Mesen: `./emulators/MesenCE-MCP/MesenCE-MCP-Windows.exe --mcp --mcp-port=<free> --enableStdout ...` (flags in AGENTS.md) as a managed background job on your own port,
  stop the PID you started. AltirraBridge PID 21700 may still be running (token
  `%TEMP%\dsh-*...\altirra-bridge-21700.token`); don't kill it.
- Atari reference data: `tests/data/atari_trace_*.json`, `shots/recon/atari_*.png`,
  `tests/data/atari_states.json` (re-captured 2026-12-16, 14/14), validators all exit 0.
  Live-RAM dumps for the play/title frames: `lead_probe_out/ram_play.bin`, `ram_title.bin`,
  `screen_play.png`, `screen_title.png` (produced by `tools/lead_play_probe.py <outdir>`).

## Deep-dive order (suggested)

### 1. Text re-layout (title + HUD) — the user's first and clearest complaint
- Design the 32-col layout: title/subtitle centred, LEVEL/ADMIRAL moved, HUD squeezed.
  The Atari text is mode-2 (`$2000` charset) and the generator bakes it into the scene; the
  HUD rows are masked+streamed by `nes_hud.c` (63 cells: labels NT row 25 cols 4-10 (SCORE),
  18-23 (TIME); values NT row 26 cols 3-10 score, 12-17 pips/RELOAD, 19-22 timer, 25-30 P1
  pips). The title scene still bakes its text via `resample` 1:1.
- Decide whether title text stays baked (re-positioned in the generator) or becomes runtime
  streamed text (`nes_hud.c`-style) — the generator has `--emit-text`/`TEXT_CODES` and the
  scene has `GD_TITLE_GT_BASE`.
- Re-run `check_decode_structure.py`, `check_text_ink.py`, `check_scene_decode.py`, build,
  and capture real title+play frames; compare to the Atari (see the layout, judge by image).
- Known constraint: 32 columns; the Atari's right-hand P1 SCORE/score (cols 31-38) cannot be
  shown 1:1 — the user asked for a squeezed/reorganised HUD, so a layout change is needed
  (e.g. compact labels to 4 cells, move P1 row). Record the design decision in the docs.

### 2. The black sub (and the boat-row colour residuals)
- Re-derive rows 20-23 (and 7-11 targets) from the Atari: how the sub's black `$00` hull,
  grey `$04`, brown `$24` and the gold ship `$2A` are produced. The current register model
  gives BK for those rows; the boat rows DO carry per-scanline glyph data (codes B5-B7
  ripples, B8-BD hull pieces — verified) but a per-line fetch was REFUTED (all rows 86.08%
  vs line0 93.57%; rows 20-23 only 93.28%). So the fix is the colour/index mapping for those
  rows: e.g., the boat-row glyphs should decode with PF0=$24 (brown #653D00), PF1=$04
  (#3E3C3F), PF2=$2A (#D2A33A) — but the black `$00` hull needs a register that is `$00`
  somewhere. Do a controlled Altirra experiment (zero GRACTL / change COLPM / per-line
  register trace) and/or a real per-scanline trace of the DLI registers.
- Also rows 7-11 (target ships drawn at sea colour in the model), rows 1-2 (clouds), and
  rows 24-25 (text colour: model `$00` #000000 vs capture `$90` #000E4D — find how the text
  colour is set; REG_SCHEDULE has PF1 0x04 at DLI10, 0x00 at DLI12).
- Subagent `colours-objects` verified: COLPM0-3=$2A gold, HPOSP `$303B-$303E`=40 48 C0 C8,
  missiles 0, gold ship at y181-190 x192-255 = PMG player (shape `$3620`).

### 3. Gameplay ("completely botched") — a full deep-dive against the Atari goldens
- The user says everything about gameplay is wrong. Start from the port's input/frame loop:
  check the mapping (D14: A fire, B OPTION, START/SELECT; pad1 = player1), the 60 Hz tick, the
  game state (`src/game.c`, `src/game_state.c`, `src/objects.c`, `src/rng.c`) against the
  validated Atari Python models (`tools/spawn_model.py`, `collision_model.py`,
  `movement_model.py`, `flow_model.py`, `sound_model.py`) and the goldens
  (`tests/data/atari_trace_*.json`). The host parity harness (`tests/host_gameplay.ps1`,
  `tools/port_parity.py`) claims 0 mismatches over 340 frames — re-run it and then check
  whether it actually drives the NES code with real inputs; a real-input Mesen session vs
  the Atari trace at the same frames (position, shots, hits, score, timer) is the S4 gate.
- Then capture real frames over a scripted play session (move, fire, hit, reload, timer
  expiry) and compare with the Atari frames in `shots/recon/`. Record each symptom the user
  will see (boat not moving / wrong position / shots wrong / collisions wrong / score / …).
- The user's report is a symptom list, not a diagnosis: get a reproducible description first
  (what is on the screen and what the user did), then compare against the Atari models.

## Session hygiene / end
- Update `HANDOFF.md` (short), append one `PROGRESS.md` entry, do not edit `AGENTS.md` for
  status, commit + push after each successful task with docs updated in the same commit
  (user, 2026-12-15). Stop anything you started. `BUGS&FEATS.md` entries stay `[~]` until the
  user confirms in play.
