# HANDOFF - Seawolf II NES port (Phase 1) - FINAL, archived

**Phase 1 (NES) is COMPLETE AND ACCEPTED BY THE USER (2026-12-17): "All playtests are green."**
This file is archived under `archive/nes/`; the root files describe the project state for the
next session/phase. Rules: `AGENTS.md`; full NES history: `archive/nes/PROGRESS.md`; bug history:
`archive/nes/BUGS&FEATS.md`; NES plan: `archive/nes/PORTING_PLAN.md`.

**Final NES ROM:** `roms/seawolf2.nes`, 65,552 B, SHA-256
`F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D` (built 2026-12-17; source
snapshot at this commit). It boots to the title, START enters play, and all user-reported issues
were confirmed fixed in play. Two-player requires Mesen Controller Port 2 = NES Controller.

## What was delivered (NES phase, summary)

- **Title:** Atari decode/palette/skyline (user-approved design), 32-col text re-layout, black
  sub fix (ANTIC mode-4 PF3), HSCROL +32 prefetch decode fix, right/gold sub as 14 OAM sprites,
  one-way ship traffic (0.8 px/frame, no reversal), title HUD, 60 Hz main loop.
- **Play:** true Atari play-object layer (independent ground truth `docs/PLAY_OBJECTS_SPEC.md`,
  `tools/play_objects_analysis.py`, `assets/atari/extracted/play_objects/`): 3 target ships as
  multi-tile 64x16 multi-colour art per type, lower-water mine glyphs in 3 scrolling wave rows,
  4 PMG clouds, player boats via row-scroll mapping, P0 black / P1 gold shots, type-7
  "SUPER SUB" banner; title/play PPUCTRL 8x8/8x16.
- **Collision:** true Atari GTIA-style pixel-overlap collision derived and validated
  (`docs/PLAY_COLLISION_SPEC.md`, `tools/play_collision_analysis.py`,
  `assets/atari/extracted/play_collision/`): latch 16,289/16,289, hits 48/48, records 74/74,
  mine-cell bytes 13,260/13,260 exact; shots destroy mines and hit all lanes only on real
  overlap, continue past misses; record/blit/burst cells; hardware-accurate scan; title ignores
  fire/stick.
- **Sound:** rewritten against real POKEY captures; AUDC decode corrected; title 4-voice tune
  with clean pulse-wave bass (voice 2 folded), play effects audible (fixed noise length-counter
  bug); title/play register gates 0 mismatches, audibility/waveform/tonality gates.
- **Rendering/HUD:** 60 Hz main loop verified (every per-frame delta 1 in attract/play/fire),
  HUD incremental scan, palette gates, 32-col HUD, title/palette/user-approved visuals.
- **Verification:** title-pixels 26/26 (round 2), gameplay 22/22, flow 19/19, smoke 5/5, display
  13/13, sound 15/15 (round 3, on 3B9A7DF8), pacing (attract/play idle), host parity 340/0,
  real Mesen frames vs Atari screens and trace reconstructions, negative controls on old ROMs.
  User's final playtest 2026-12-17 is the accepting gate; all `[~]` bug entries became `[x]`.

## Technical debt / open items for the next session (not user-reported bugs)

- **Pacing stalls on F21ED900:** attract/play idle/fire+right pass, but `tests/nes_pacing.mjs`
  reported play fire held 1 stall/300 frames and fire+left 3/150 (frame budget from exact
  collision ~3.5-5.7k cycles with 4 shots + mine redraw ~7.8k + ship move ~4.4k). A
  precompute-next-presentation attempt overflowed bank 1. User did not report it; fix/optimise
  and re-verify if NES polish continues.
- **Tests stale on F21ED900:** `tests/nes_title_pixels.mjs` (play OAM pool/round-2 layout),
  `tests/nes_gameplay.mjs`, `tests/nes_play_frames.mjs` still assume round-2 OAM/art; the lead
  did not re-run smoke/display/flow/replay/sound on F21ED900 (only boot/title/play frames +
  the subagent's host parity/probe). Refresh these before relying on the suite.
- **Sound gate** last full run was on `3B9A7DF8` (sound-3) before gameplay-3's later edits; the
  sound source is unchanged since, but re-run `node tests/nes_sound.mjs` on a fresh build.
- **Mine art:** 8x12 mask built by the generator from the user reference with an assert; no
  real-frame pixel crop comparison was recorded. Burst left-edge clip art and burst PF latch
  bits are documented residuals (outcome-neutral for hits).
- **Bonus-message/HUD follow-up items** (position, 6-digit threshold 009500, message persist on
  title, bottom-left artifact) had **no dedicated code change recorded** after the report; the
  user's final all-green verdict closed them, but if they reappear, check
  `lead_probe_out/round3_feedback/` and `nes_hud.c`.
- **Older residual approximations:** title only f1 boat art (no f116/273/279 families, no f3555
  attract re-init); title LEVEL/HIGH SCORE text baked (no live update); GTIA P/M overlay on
  surface-boat rows not decoded; two-player full round/bonus flow not played by a person
  (p2_fire replay game=0; port 2 needs NES Controller); sound approximations (folded voice 2,
  triangle timbre, 15/6 volume scaling, play noise multiplexing boom>shot>ch3, ch3 93-step vs
  POKEY 31-step, console-hold mute, held-START INIT); tight bank pressure (bank 1 has 241 B
  free at F21ED900; fixed bank 275 B free); 0.8x sub-pixel phase ±1 px; one 0-2 game_frames
  hiccup in scene-upload transitions. RNG sequence approximation (G3) accepted by the user.

## How to run / evidence

- Build: `./build.ps1` (cross-process mutex; BUILD OK checked). Mesen (own free port; stop PID):
  `./emulators/MesenCE-MCP/MesenCE-MCP-Windows.exe --mcp --mcp-port=9400 --enableStdout --doNotSaveSettings --preferences.pauseWhenInBackground=false --preferences.pauseWhenInMenusAndConfig=false --preferences.disableOsd=true --video.videoFilter=None --nes.region=Ntsc`
  then `MESEN_MCP_URL=http://localhost:9400/mcp`; tests accept `NES_ROM`/`NES_NOI` overrides.
- Commands: `node tests/nes_pacing.mjs --frames 300`; `node tests/nes_replay.mjs play_idle play_move play_fire`
  (p2_fire needs Port 2 set on a private Mesen copy); `node tests/nes_title_pixels.mjs`;
  `node tests/nes_gameplay.mjs`; `node tests/nes_flow.mjs`; `node tests/nes_smoke.mjs`;
  `node tests/nes_display.mjs`; `node tests/nes_sound.mjs`; `pwsh -NoProfile -File tests/host_gameplay.ps1`;
  `python tools/sound_validate.py --captures`; `python tools/play_objects_analysis.py`;
  `python tools/play_collision_analysis.py`.
- Evidence (git-ignored/local): `shots/gates/{final2,title_finish,gameplay_finish/v2,v3,sound_finish}/`,
  `lead_probe_out/{handoff_round3,round3_feedback,sound3,gameplay3,lead_verify2}/`;
  docs `docs/{PLAY_OBJECTS_SPEC,PLAY_COLLISION_SPEC,STAGE4_GAMEPLAY,STAGE6_SOUND,TITLE_ANIMATION_PLAN,STAGE3_DISPLAY,ATARI_RE_SPEC,atari_models,VERIFICATION_POLICY,PLAYTEST}.md`;
  tools `tools/{play_objects_analysis,play_collision_analysis,sound_validate,gen_nes_display,gen_nes_sprites,port_parity}.py`;
  new port sources `src/nes/{gfx_display_playobj.c,gfx_display_collide.c,collide_art.h,gfx_display_lsub.c}`.
- Hygiene: all round-3 agents and emulators stopped; no further commits by the agent unless the
  user asks; the NES phase was committed and pushed on `qwen4-test` with the archive.

## Next phase

`PORTING_PLAN.md` (NES) specified Phase 1 only; Game Boy (GBC/DMG) work comes after NES and needs
its own plan (`GB_PORT_PLAN.md`) and user go-ahead. The next session should read the fresh root
`HANDOFF.md`, then this archived file if NES work resumes.
