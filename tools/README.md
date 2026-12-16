# Tools (run from the repo root; Python via `python -I`)

Base tools copied from `C:\dev\AI\!ATARI_PORTS\KetstoneKapers-port\tools`. Only the default XEX path, docstrings/examples and one warning were changed for Seawolf II; check hard-coded addresses before use.

| Tool | Purpose |
|---|---|
| `dump_xex.py` | Split the XEX into segments (`assets/atari/segments/`, git-ignored). |
| `dis6502.py` | Linear 6502 disassembler for a file at a base address, with Atari register annotations. |
| `disasm_stats.py` | Summarize an Altirra disassembly listing (routine boundaries, targets, address references). |
| `altirra_probe.py` | General AltirraBridge CLI: disasm, capture, memdump, profile, memsearch, input. Boots `xex/Seawolf II.xex` by default. |
| `atari_snapshot.py` | Deterministic fresh boot + input timeline, screenshot, RAM dump, hw state. Gives a Seawolf II XEX default. |
| `atari_trace.py` | Stage 1 step 3: per-frame live-trace runner for Seawolf II (rewritten from the inherited Keystone Kapers one). 11 scenarios — first half (title/attract timeout, OPTION/SELECT, idle/fire/move, two-player fire, 4400-frame attract timeout) plus the second half (one-player natural expiry and the `$3089` question, two-player bonus branch + high score + post-return START, second START during play); every scenario starts from a fresh boot (same recipe/reference as `atari_states.py`) with real input only (no pokes), per-frame diff capture of `$004E`/`$04C0`/`$0500`/`$15AC`/`$1F6A`/`$2500`/`$3000`/`$3300` blocks + boundary/event hw samples. `--scenario all\|name[,name]`, `--token`, `--no-quit`; writes `tests/data/atari_trace_<name>.json`, `shots/recon/atari_trace_*.png`; exits 0 iff all checks pass. Evidence, format and findings in `docs/atari_traces.md` (§8 = second half). **Run on a fresh AltirraBridgeServer** (first-boot phase; one full run of all 11 scenarios ≈21 min). |
| `rng_model.py`, `spawn_model.py`, `spawn_validate.py` | Stage 1 step 4a: POKEY RANDOM call-site policy + target spawn/progression state machine + host validator against the 11 step-3 goldens (100% agreement, exit 0; no emulator). Docs: `docs/atari_models.md`. |
| `collision_model.py`, `collision_validate.py` | Stage 1 step 4b: shot lifecycle (fire/decay/reload), GTIA collision scan + hit/record bookkeeping, BCD scoring, explosion records/blit, SFX counters + host validator against the same 11 goldens (0 mismatches / 2,007,460 bytes, 122 collision events, exit 0; no emulator). Reuses 4a's `SpawnModel` via the `hit_probe` contract. Docs: `docs/atari_models.md` §"Collision and scoring". |
| `movement_model.py`, `movement_validate.py` | Stage 1 step 4c: object movement / row scrolling / display list — the `$1277` fine-scroll helper, the eight HSCROL row-pairs and their LMS pointers, spawn/despawn DL writes, the type-7 banner, player movement + fire, boat drift, the cadence gate/presentation block and the two VBI exit quirks (attract page-flip one-frame lag; the `$D01F` bit-0 early exit) + host validator against the same 11 goldens (0 mismatches / 2,123,718 bytes over 7 windows, exit 0; no emulator). `--dump-all` / `--dump-display NAME` write the per-frame DISPLAY MODEL STATE (`docs/display_model_state.json`, 21,910 frames) for the Stage 3 renderer. Docs: `docs/atari_models.md` §"Object movement and row scrolling". |
| `flow_model.py`, `flow_validate.py` | Stage 1 step 4d: round/mode/timer/flow state machine — `$04C6` mode flag + all write sites, INIT_ATTRACT/INIT_GAME/INIT_SHARED contents, the `$3087/$3088/$3089` timer block, the expiry decision (best-score copy, `$30A6` ladder BCD(5+45·n), per-player qualification flags, bonus message vs return-to-attract), the foreground console loop (START/SELECT/OPTION, release-wait VBI exits), title-page rows (rank `$2EB8`, HIGH SCORE `$2ED6`, message `$26C6`, `$CA-$CD`) and the `$04CC/$04CD` attract timeout + host validator against the same 11 goldens (0 mismatches / 1,542,240 bytes, 48 hit events, 3 round-end decisions, 9 INIT episodes, exit 0 twice; no emulator). Closes the rank-row "re-point" open item (writer `$1009-$1021` every full VBI; the f85 lag = console-hold VBI exits). Docs: `docs/atari_models.md` §"Round, mode and timer flow". |
| `sound_model.py`, `sound_validate.py` | Stage 1 step 4e: sound-state model — SFX counters `$3084`/`$3085` (set `$1F`/`$20`, odd-`$14` decrements, volume envelopes 8→0 / 15→0 from `$1EA2/$1EC2/$1EE2/$1F02`), the type-5/6 ch3 periodic-noise and type-7-slot-1 ch4 tone blocks, the title-music player (`$30B2` step, 4×32-entry pitch tables `$08C1/$08E1/$0901/$0921`, control `$A6/$A4/$A4`, ch4 volume cycle, 128-active/128-silent blocks) and the per-frame POKEY write schedule computed from the image + host validator against the same 11 goldens (0 mismatches / 88,284 bytes over `$3084/$3085/$30B2/$3012`, 122 boom events = 4b's collision events, exit 0 twice; no emulator). The live POKEY inventory stays step 6. Docs: `docs/atari_models.md` §"Sound state". |
| `atari_sound_trace.py` | Stage 1 step 6: **live POKEY sound capture** in real play. Fresh boot per scenario (imports `atari_states.Runner`), real input only, two sources per frame — AltirraBridge `POKEY_TRACE` bus-write trace (cycle-exact `{tick,chip,reg,value}`, keeps within-frame repeats) **plus** a per-frame `POKEY` register snapshot as a drop-proof cross-check; `pokey_trace_start` after boot. 6 scenarios / 5,250 frames: `title_attract` (title tune, 128/128 blocks), `play_idle`, `play_fire`, `p2_fire` (two-player), `type7_window` (type-7 ch4 + type-5/6 ch3), `console_hold` (hold-exit mute). `--scenario all\|name[,name]`, `--token`, `--no-quit`, `--no-warmup`; writes `tests/data/atari_sound_<name>.json`; exits 0 iff all checks pass. Needs a running AltirraBridgeServer (quit at end unless `--no-quit`). Findings + live-vs-step-4e agreement (the SFX envelope index is **pre**-decrement, not 4e's post) in `docs/atari_sound_inventory.md`. One full run ≈6 min. |
| `extract_atari_assets.py` | Stage 1 step 5: byte-exact extraction into `assets/atari/extracted/` + manifest; `--verify` checks sha256/size/round-trip/provenance/determinism. |
| `count_display_variants.py` | Measured fine-X/coarse tile-variant counts over the 11 goldens (option-A CHR evidence). |
| `check_palette_fit.py` | Measured palette/attribute fit (G4 evidence). |
| `atari_dlkit.py` | Shared DL walk / mode decode / 0.8x resample kit for the step-5 tools. |
| `patch_nes_header.py` | Forces iNES vertical mirroring (mapper 30), for the future NES build script. |
| `atari_profile_stage0.py` | Stage 0 named-scenario Altirra profiler (title/play/bonus/timer); writes `tests/data/atari_profile_*.json`. |
| `atari_raster_trace.py` | Per-frame display-list LMS/HSCROL/palette trace (play/title); writes `tests/data/atari_raster_*.json`. |
| `atari_raster_events.py` | Emits the live DLI/raster event table `tests/data/atari_raster_events.json`. |
| `atari_capture_stage0.py` | Deterministic title/dense-play/bonus Atari screenshots for Stage 0 previews. |
| `make_08_preview.py` | Builds the 0.8x (256x216) previews and comparison sheets from captured frames. |
| `extract_title_frame.py` | Stage 2: fits the capture<->ANTIC-screen vertical offset by matching decoded mode-2 text rows against `shots/stage0/atari_title.png`, then commits `assets/atari/extracted/screens/title_frame_atari.png` (320x216) + `title_frame.json` as the title-conversion source. |
| `gen_nes_art.py` | Stage 2: converts that frame to NES background data per gate G1 (0.8x picture rows, detected text rows reported) - 2bpp CHR, 32x30 nametable, per-16x16-cell attribute bytes, 4 palettes - emitted as committed `src/nes/gfx_title.{c,h}`; writes `build/stage2/gen_nes_art_report.txt` and a preview PNG. Deterministic. **Superseded by Stage 3** (`gen_nes_display.py`); its output is archived to `archive/stage2_gfx/`. |
| `analyse_display.py` | Stage 3: decodes one golden-trace frame to a 320x216 GTIA image using the validated display model (row table + live LMS/HSCROL from `docs/display_model_state.json`, mode-4 charset `$3800`, mode-2 charset `$2000`, 13-event DLI band schedule). `--dump PNG` writes an RGB preview. Used to ground the renderer design. |
| `compare_display.py` | Stage 3: compares a decoded frame against an Altirra capture (active-area crop, per-row diff histogram). Used for the reference-fidelity number in `docs/STAGE3_DISPLAY.md` §5. |
| `gen_nes_display.py` | Stage 3/5 renderer front-end: one golden display state -> NES scene data (mask engine rows 15/20/25/26, `--tile-cap 200`, `--emit-text` -> `src/nes/gfx_text.{c,h}` 48 glyph tiles at GT_BASE 200). See `docs/STAGE3_DISPLAY.md`, `docs/STAGE5_FLOW.md`. |

| `gen_nes_sprites.py` | Stage 4: builds the object-layer sprite tiles (OBJ pattern table) as committed `src/nes/gfx_sprites.{c,h}` - byte-exact extracts from `mem_0400_3BFF.bin`: PMG glyphs `$0945/$094D/$0955/$095D`, shot shape `$1F42` masked `$C0` (as the `$0A3E` draw block does), burst shapes `$1F4A/$1F52`, and mode-4 charset `$3800` glyphs `02/03/12/13/20/21/26` for target types 1-7 (provisional eye-pick; the original's on-screen glyph mapping is an open RE item). Deterministic. |
| `host_parity.c`, `port_parity.py` | Stage 4 host parity harness: compiles the shipped shared sources (`src/game.c`, `game_state.c`, `objects.c`, `rng.c`) with `zig cc` against a scripted input timeline and compares every frame's mirrored `$3000/$04C0` state against a reference driver built from the validated models (`UniformSource`, `SpawnModel`, `CollisionModel`, `FlowModel`) in the same VBI order. Run via `tests/host_gameplay.ps1` or `python tools/port_parity.py`; exit 0 = 0 mismatching bytes. Latest: 340 frames, 0 mismatches. |
| `atari_live.py` | Shared AltirraBridge helpers (find newest token, connect, NTSC fresh boot + 320 frames, console press, 8/16-bit reads). Imported by Stage 1 scripts. |
| `atari_xref.py` | Static xref/recursive-descent helper used for the Stage 1 address map. |
| `atari_verify_anchor.py` | Fresh-boot live anchor check for the Stage 1 map: RAM image diff, mode flag, DL, vectors, timer, SELECT/OPTION/START, timeout restart; writes `tests/data/atari_anchor_verify.json` (13 checks). Needs a running AltirraBridgeServer and quits it at the end. |
| `atari_states.py` | Stage 1 step 2: deterministic real-input state-capture runner (no pokes; fresh boot each scenario; 14 scenarios: title/player/OPTION/START, movement clamps, fire/reload, timer expiry/return, hits/score/explosion, bonus/rank decision, high score, ENSIGN). `--scenario all\|name[,name]`, `--token`, `--no-quit`; writes `tests/data/atari_states.json`, `shots/recon/atari_<name>.png`; exits 0 iff all checks pass. Evidence in `docs/atari_states.md`. **Run on a fresh AltirraBridgeServer and finish with `--scenario all`** (a subset run overwrites the manifest; the first boot on a reused server lands 1 frame late vs INIT_ATTRACT, shifting title PNG hashes). |

## Not copied yet

The game-specific RE/asset/model generators and test harnesses from the sibling ports. Look at their `tools/README.md` and copy/adapt when the plan needs them:

- River Raid: `C:\dev\AI\!ATARI_PORTS\river-raid-port\tools` (capture, model/validation, renderers, entity asset generators).
- Road Race: `C:\dev\AI\!ATARI_PORTS\road-race\tools`.
- Keystone Kapers: `C:\dev\AI\!ATARI_PORTS\KetstoneKapers-port\tools` (coverage, per-frame trace/events/sound, recursive-descent disassembler `rdis.py`, game models).

## Notes

* The AltirraBridge SDK lives at `F:\Emu\Atari800\Altirra\AlitrraBridge\sdk\python`.
* Always redirect AltirraBridgeServer stdout/stderr to files; see `info/ALTIRRA_BRIDGE_NOTES.md`.
* `frame(n)` is a gate: the next command waits for `n` emulated frames.
* The bundled GBDK `lcc` needs `-mmos6502:nes` (not `-mnes`) for NES targets.
* Boot/input recipe for Seawolf II (`atari_live.boot`, `atari_states.Runner.boot`):
  `config("video","ntsc")`, `fresh()`, `boot(XEX)`, 320 frames; console keys via
  `a.consol(**{name:True})` held 4 frames then released; joystick via
  `a.joy(port, direction, fire=...)`; START flips `$04C6` in 1 frame, SELECT/OPTION in 2-3.
  The start sequence in `atari_trace.py` and `tests/mcp_client.mjs` is not Seawolf II's.
* AltirraBridge determinism: use a fresh server per full `atari_states.py` run; compare
  manifests ignoring `meta.generated_utc`.

## ppu_composite.mjs
Render a frame from live PPU state (nametable+attributes, CHR, palette RAM read through
Mesen MCP) into a PNG. Use when `mesen_take_screenshot` is unreliable (it returns
corrupted frames on some hosts): `node tools/ppu_composite.mjs <attract|play> out.png`.
Background layer only; sprites not composited. Not an emulator screenshot - label it as a
PPU-state composite in docs.
