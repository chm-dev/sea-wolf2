# NEXT SESSION — deep-dive brief (written 2026-12-16 16:30 by the lead)

> **SESSION 4 COMPLETE (2026-12-17):** the remediation session 4 executed the directives in
> this brief (DeepSeek subagents, lead verification): 60 Hz loop fix, title finish (right/gold
> sub, one-way ships, speed), gameplay re-derivation/rewrite, sound rewrite, S3-S6 gates green.
> **Do not reuse the tasks below.** Current state: `HANDOFF.md`; playtest checklist:
> `docs/PLAYTEST.md`; final ROM `roms/seawolf2.nes` SHA-256
> `8555A55E23601F47663BB0E8DD868793D09EFB724FB05F6785BB8D662534F692`. Residuals: HANDOFF
> "Open / residual".

Read this FIRST, then `AGENTS.md`, `HANDOFF.md`, `docs/VERIFICATION_POLICY.md`,
`BUGS&FEATS.md` → "USER PLAYTEST 2026-12-16".

The user ran the latest ROM (`roms/seawolf2.nes`, built from commit `591c31c`, 65,552 B) in
Mesen and gave a new verdict. The title is closer to the original; these findings are OPEN:

**STATUS 2026-12-16 19:45 (remediation session 2):**
- §1 (text re-layout + HUD) **DONE** - title text re-laid-out, HUD squeezed to 32 cols and
  streamed on both scenes (`shots/remediation/gate_title_v8.png`, `gate_play_v8.png`).
- §2 (black sub) **DONE** - cause was not PMG and not tiles: ANTIC mode 4 is a FIVE-colour
  character mode; screen-code bit 7 switches the `11` pixel pattern from PF2 to
  PF3=COLPF3 (`$D019`; OS shadow `$02C7` = `$00`) without complementing the pixel bits. The
  sub art ($B8-$C0) uses those codes; the decoder treated bit 7 as complement -> gold PF2.
  Fixed in `tools/analyse_display.py` (+ palette engine packing in `tools/gen_nes_display.py`);
  regenerated both scenes; real frames `gate_title_v9.png`, `gate_play_v9.png` show the black
  hull. Live proof in the PROGRESS 2026-12-16 entry.
- §3 (gameplay deep-dive) is still open, but the user's **2026-12-16 20:05 request comes
  FIRST: title water palette + title animation** -> see §0 below. Remaining display residual:
  the GTIA P/M player overlay on the surface-boat rows is still undecoded (~500 px on the
  title; see HANDOFF).

## SESSION 4 START HERE (written at the end of session 3, 2026-12-16 ~22:55)

**Read `HANDOFF.md` and the top of `BUGS&FEATS.md` first - they are authoritative for the
current state.** Sections §0-§2 below are DONE/superseded (title palette, decode, skyline,
first-pass title animation; see `docs/STAGE3_DISPLAY.md` §12-§13 and
`docs/TITLE_ANIMATION_PLAN.md` §7). Do not reuse §0A/§0B as the current task.

User directives for the next agent (2026-12-16 22:16 + follow-ups):
- You are the **orchestrator**; spawn DeepSeek subagents for the work, keep your own context
  only for verification and status tracking, and bring the project to an end.
- **Gameplay logic is completely wrong** (user) - re-derive and rewrite it; §3 below is the
  starting brief only. **Sound is very off** (user) - recapture POKEY in real play and rewrite.
  Everything done before session 3 was by a smaller model: do not trust the Stage 4-7 work or
  tests; verify against real Altirra captures/traces and real Mesen frames.
- Title issues reported by the user on the latest ROM and NOT to be solved in session 3: the
  right (gold) sub tile is off (left sub looks good); the ships must move only in ONE direction
  through the screen (currently back and forth). The lead also saw the title boat animation move
  only ~0.44-0.5 px/frame in a 10-frame capture (possible 30 Hz title loop). See BUGS&FEATS.
- User playtests the ROM; the lead verifies (real frames, traces, builds). No commits by the
  lead (the user commits). Stop every emulator/server you start.

## 0. NEXT TASK (user, 2026-12-16 20:05): title water palette + dynamic title, BEFORE gameplay

User's words: *"Title screen is still not correct. We need to find palette which would
replicate water gradient from atari. Also title screen is dynamic - ships and boats are
scrolling through the playfield and water waves are moving. We need to fix that before we get
to gameplay."* Info gathered by the lead (not fixed yet) — all **verified** unless marked.

### 0A. Palette / water gradient

Atari title bands (`shots/recon/atari_title_attract.png`, active 320x216, modal colour per
row; GTIA value -> RGB from `tools/analyse_display.py` CMAP):

| rows (y) | GTIA (BK) | RGB | what |
|---|---|---|---|
| 0-17 | 0x36 | (173,82,22) | sky brown |
| 18-25 | 0x38 | (200,109,57) | sky orange-brown |
| 26-33 | 0x3A | (240,147,101) | sky salmon |
| 34-44 | 0x3C | (255,182,140) | sky pink (hills 0xC4=(0,95,0) overlay from y34; sun 0x2E=(255,234,143); clouds 0x0C=(205,198,210)) |
| 45-82 | 0x94 | (0,72,157) | water dark blue |
| 83-130 | 0x96 | (0,110,197) | water mid blue |
| 131-215 | 0x98 | (42,136,224) | water light blue |

Current NES title (real Mesen frame `shots/remediation/gate_title_v9.png`, scene at y=8, bands
measured on the same rows):
- y 8..25 = backdrop sea (21,95,217) — **0x36 band missing** (renders as sea).
- y 26..33 = NES 0x17 (153,78,0) brown; y 34..41 = NES 0x26 (254,129,112); y 42..52 =
  backdrop (hills/green **missing**); y 53..89 = NES 0x1C (0,124,141) teal; y 90.. = backdrop.
- Water: 0x94 -> NES 28 (teal 1C), 0x96 -> NES 17 (11) and 0x98 -> NES 17 (11): **the two
  lightest water bands merge**, so the Atari's 3-step water gradient is only teal + sea in the
  NES frame.

**Root cause 1 (verified, important): the NES PPU renders palette index 0 as the universal
backdrop $3F00, but the generator treats each palette's entry 0 as a per-cell colour.**
Evidence: live Mesen read (`mesen_read_memory` NesPpuMemory $2000/$23C0/$3F00 + `mesen_get_tilemap_tile_info`):
nametable/attribute/CHR/palette exactly equal the generated tables (`gd_title_*`):
tile 0 = all zeros; attr bytes 0..7 = 0x55 (palette 1) at y 8..25; tilemap (100,10) = tile 0,
palette 1; palette RAM = `11 1C 08 27 18 17 11 11 0B 17 26 10 11 0D 27 08`. Palette 1 entry 0
= 0x18 (brown 24) and palette 2 entry 0 = 0x0B (green 11) are **non-backdrop**, so the cells
that use local index 0 (the flat 0x36 sky, the hill fill) display $3F00 = 0x11 sea instead.
Current title palettes (`build/stage3/title_report.json`):
`[[17,28,8,39],[24,23,17,17],[11,23,38,16],[17,13,39,8]]` (palettes 1 and 2 bad; p0/p3 fine
because entry 0 = 17). Play scene palettes have the same issue
`[[17,28,8,39],[24,23,17,17],[28,11,55,17],[17,13,39,8]]`. **`tools/render_scene.py` also
models it wrong** (`entry = pram[p*4+ci]` for ci=0 reads the palette's entry 0, not $3F00) —
that is why the static render looks right while the real frame differs. Fix plan: palette
cover must keep **entry 0 = backdrop** and pack the other 3 entries per palette; cell colour
sets may contain at most backdrop + 3 colours; update `render_scene.py` to the PPU rule
(index 0 -> pram[0]) and keep the real-frame check; the title screen's own regression check
should assert the band rows in a real Mesen frame.

**Root cause 2 (verified): the nearest-colour table is not the emulator's palette.** The
generator maps Atari CMAP RGB -> nearest in `NES_PAL` (`tools/gen_nes_display.py`; a copy is in
`tools/render_scene.py`), which is an FCEUX-ish table. Mesen (default palette) renders e.g.
0x18 = (107,109,0) not (172,124,0); 0x17 = (153,78,0) not (228,92,16); 0x1C = (0,124,141) not
(0,136,136); 0x26 = (254,129,112) not (248,120,88). Measured via `mesen_get_palette`
(cpuType "Nes"; prints the 32 current palette entries as RGB): 0x11=(21,95,217) sea, 0x1C=(0,124,141),
0x18=(107,109,0), 0x17=(153,78,0), 0x26=(254,129,112), 0x0B=(0,79,8), 0x27=(234,158,34),
0x08=(51,53,0), 0x0D=(0,0,0), 0x2D=(173,173,173), 0x10=(21,95,217). So the mapping that was
optimised against NES_PAL is not what Mesen shows; candidate indices for the 3 water steps
must be picked against the **Mesen** master palette (measure candidates by writing them to
palette RAM / a probe screen and reading `mesen_get_palette`, or from the Mesen palette file).
Atari targets: (0,72,157) dark, (0,110,197) mid, (42,136,224) light; 0x1C teal is a poor match
for the dark band (too green). Mesen 0x10 and 0x11 both measured (21,95,217) — check the
master palette; candidate blues to test: 0x01/0x02/0x12/0x10/0x11/0x1D/0x21... (verify each
in Mesen, do not trust NES_PAL). Keep backdrop = NES 0x11 (sea) as the universal colour 0.

Budget: after the entry-0 fix there are 1 backdrop + 4 palettes x 3 colours = **13 distinct
BG colours** (same 13 as before but now correctly allocated; the title report says
distinct_nes_colours=11 with 34 tile_conflicts and the sun 0x2E -> 55 / 0x3C -> 56 partly
folded). Title colour needs: water 3 (+ backdrop sea), sky 4 (0x36/0x38/0x3A/0x3C), hills 1
(0xC4), sun 1 (0x2E), clouds 1 (0x0C), boat/sub 3 (0x00/0x04/0x24), gold 1 (0x2A), HUD ink 1
(black 13) -> more than 13: decide the priority; the user asked for the **water gradient**,
so 3 distinct water blues must survive. Report fields to watch: `palettes`, `distinct_nes_colours`,
`tile_conflicts`, `conflict_at`.

Evidence helpers (git-ignored): `lead_probe_out/palette_facts.py` (Atari/NES bands),
`lead_probe_out/bands3.py` (modal rows Atari vs generated render vs real frame),
`lead_probe_out/nt_cmp.py` + `chr_cmp.py` (PPU tables vs generated),
`lead_probe_out/nes_mem2.mjs` / `nes_mem3.mjs` / `nes_tm.mjs` / `nes_pal2.mjs` (Mesen reads +
tilemap tile info + palette), Mesen 9117 was used; stop your own PID.

### 0B. Title animation

Verified from `tests/data/atari_trace_title_attract.json` (400 frames, per-frame display-list
LMS + `$3008..` HSCROL counters) and live Altirra frame diffs at ~380/1200/2000/4000 frames:

- **Only the three top row-pairs move**: visible rows 6-7 (y 48-63), 8-9 (y 64-79), 10-11
  (y 80-95) = Atari rows 7-8/9-10/11-12 and counters `$3008[0]/[1]/[2]`. They contain the
  surface boats **and their wave/ripple art** (screen codes B5-B7 ripples, B8-BD hull) — this
  is the "ships and boats scrolling ... water waves moving" the user sees. The rest of the
  title (text rows 12-17, lower sea, the sub/player-boat rows 20-23) is **static**: their
  LMS/counters are constant over the 400-frame trace and in the 3,000-frame
  `atari_trace_attract_timeout` trace; live frame diffs show only rows 50-59 / 66-75 / 82-91
  changing.
- Motion: counters cycle every **2 frames**; on counter wrap the row's LMS changes by 1 byte
  (the scroll helper `$1277`: coarse 1 byte = 4 logical = 8 physical px, HSCROL counter*2 px):
  rows 6-7 and 8-9: counter **decrements** (2,1,1,0,0,3,3,2...), LMS **+1** at wrap -> scrolls
  **left** ~1 physical px/frame; rows 10-11: counter **increments** (1,2,2,3,3,0,0...), LMS
  **-1** at wrap -> scrolls **right** ~1 px/frame. LMS wraps inside the 40-byte row window
  (trace ranges: pair0 10095..10130, pair1 10201..10226, pair2 10274..10304 — the boat art
  repeats around the 40-byte row). The first 4-5 frames of the trace show the counter/LMS
  phase; frame 1 is the generated scene's source frame.
- Live extras: the BK band-boundary **row 82/83 and 130/131 flip** full-width by one row on
  some frames — the DLI5/DLI8 handlers call the `$1594` WSYNC delay shim whose loop count
  comes from `$14` (frame-counter low nibble); a 1-row colour flicker, harmless to replicate
  or ignore.
- The attract mode also runs the live spawn system (docs/atari_models.md: demo targets spawn
  in attract; 33 spawns in the 4400-frame `attract_timeout`) — the 3 boats in the title rows
  are that art; for the first fix scroll the baked rows as above (the shown motion), a later
  refinement could reuse the port's target/spawn logic.

Port state: the title scene is a **static** bake from `title_attract` f1
(`gd_title_chr/map/attr/pal`); `GD_TITLE_SCROLL_VARIANTS 0` (report `scroll_variants: 0`) —
no pre-shifted strips. The play scene already has a pre-shifted strip mechanism
(`SCROLL_ROW 21`, 4 variants, `gd_play_scroll`, runtime in `nes_display.c`/`nes_upload.c`) that
the title animation can copy: 3 row-pairs x 4 fine phases (or per-row strips) generated from
the decoded 320-px `img` rows 48..95 (the 0.8x-resampled title art), with the runtime updating
the nametable rows per frame (or whole rows streamed) at 1 px/frame in the Atari directions.
The title text/HUD must stay as-is; HUD rows are streamed (don't overwrite them). The title
scene must keep `--mask-engine-rows --emit-text` generation and the real-frame gate.

Evidence helpers (git-ignored): `lead_probe_out/title_anim2.py` (trace per-row LMS/counter),
`title_anim_raster.py` (`atari_raster_title.json`), `title_anim_trace.py`,
`title_live_anim.py` / `title_live_anim2.py` (live Altirra frame diffs), `attract_anim.py`
(4400-frame attract trace).

### 0C. Orchestration rule for the next session (user, 2026-12-16 20:05)
- The **main orchestrator should spawn DeepSeek subagents** (not qwen4) — **up to 3 DeepSeek
  subagents** can be spawned. Give each a self-contained brief (as below), verify their
  results yourself.
- In the 19:45 session `list_subagent_models` only authorized `qwen4-fast` for subagents
  (provider `opencode-go` was rejected), so check the DeepSeek subagent route/config first
  (the session model is `opencode-go/deepseek-v4.1-flash`); if the route is unavailable, report
  it to the user rather than silently using qwen4.
- Do 0A (palette) and 0B (animation) before the gameplay deep-dive (§3).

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

- The lead is the ORCHESTRATOR: deep-dive/analyse yourself, then **delegate the build/fix
  work to DeepSeek subagents (user rule 2026-12-16 20:05; up to 3), not qwen4** — see §0C.
  Give each a self-contained brief; verify every outcome yourself (re-run the commands, look
  at the real frames). A subagent report is a claim. (The old AGENTS.md qwen4 rule is
  superseded for this session by the user's instruction; the lead did the 19:45 fixes itself
  because qwen4 failed on them.)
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

**First: §0 above (title water palette + title animation) — the user's 2026-12-16 20:05
request. Only then the parts below (§1-§2 are already done; §3 gameplay remains).**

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

### 2. The black sub (and the boat-row colour residuals) — DONE 2026-12-16
- Resolution (verified live, see PROGRESS 2026-12-16): the sub is playfield art in ANTIC mode
  4 inverse cells ($B8-$C0) and mode 4 is a FIVE-colour character mode. Screen-code bit 7
  selects PF3=COLPF3 for the `11` pattern (COLPM/COLPF/PF3 never written by the game; the OS
  VBI loads `$02C7` = `$00`), and does not complement the pixel bits. The sub art is
  pixel-identical to the normal boat art ($38-$40) except every `$2A` gold pixel is `$00`
  black. GRACTL=0 leaves the sub unchanged (so not PMG); live capture colours 00/04/24/98.
  Fixed in `tools/analyse_display.py` (mode-4 map + INIT PF3) and the palette packing in
  `tools/gen_nes_display.py`; regenerated title/play; real frames `gate_title_v9.png`,
  `gate_play_v9.png`.
- Remaining residual: the GTIA P/M player overlay on the surface-boat rows (4 players, HPOSP
  `$303B-$303E`, SIZEP=0, shapes `$341C/$351C/$3620/$3720`, COLPM `0C/0C/0E/0E` -> `2A` at
  DLI2; live on/off diff ~500 px in title rows 13-92) is not decoded. Not needed for the sub.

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
