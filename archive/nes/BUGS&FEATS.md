# BUGS & FEATS

Status: `[ ]` open · `[~]` fixed, waiting for the user's playtest · `[x]` confirmed in play by the user · `[-]` not being pursued.

# BUGS

## FINAL USER PLAYTEST 2026-12-17 - ALL GREEN

User verdict after checking the round-3 ROM: **"All playtests are green."** The project is accepted by
the user. Final ROM `roms/seawolf2.nes`, 65,552 B, SHA-256
`F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D`.

- Every `[~]` entry in this file (fixed, awaiting playtest) is now `[x]` confirmed in play.
- The four bonus-message/HUD follow-up items (bonus message position, 6-digit threshold, message
  persisting on the title, bottom-left artifact) are marked `[x]` per the user's final all-green
  verdict; note that **no dedicated code change was recorded for them after the report** - if they
  ever reappear, reopen them. User clarified the "score number wrong" was the threshold in the
  bonus message, not the HUD score rows.
- **Not user-reported bugs, but known technical debt for the next session** (details in
  `archive/nes/HANDOFF.md` "Technical debt"): pacing stalls on the final ROM while firing
  (fire held 1/300, fire+left 3/150); tests stale on F21ED900 (`nes_title_pixels` play OAM,
  `nes_gameplay`, `nes_play_frames`) and smoke/display/flow/replay/sound not re-run on the final
  ROM by the lead; sound gate last run on 3B9A7DF8 before later gameplay edits; mine real-frame
  pixel compare not recorded; burst left-edge clip / burst PF latch bits; title f1 boat art only;
  rank/high-score text baked; GTIA P/M overlay; 2P full flow not played by a person; sound
  approximations (voice 2 folded, triangle timbre, 15/6 scaling, noise multiplexing, console-hold
  mute, held-START INIT). RNG sequence approximation accepted by the user.
## ROUND-3 STATUS 2026-12-17 ~14:15 - ROM F21ED900 (built; user check requested)

**Current ROM:** `roms/seawolf2.nes`, 65,552 B, SHA-256
`F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D` (snapshot
`lead_probe_out/handoff_round3/seawolf2_F21ED900.nes`). Lead quick check: boots to title, START
enters play, real frames save ok (`lead_probe_out/handoff_round3/F21ED900_{title,play}.png`).
Fresh round-3 subagents (sound-3, gameplay-3, collision-re) - old ones not reused.

- [x] **Title bass noise → clean wave** (item 1) - FIXED (sound-3): bass now 50% pulse on pulse 1
  with volume 7→0 envelope; voice 3 → pulse 2, voice 1 → triangle; **voice 2 (middle harmony)
  folded/dropped**; noise silent in title; play sound unchanged. Gates: title 850 frames 0
  mismatches, 0 avoidable retriggers, 15/15 SOUND PASS; bass HNR +7.7 dB vs -6.7 dB noise on old
  ROM; WAV `shots/gates/sound_finish/audio_title_listen3.wav`. User listen/check pending.
- [x] **Shot collisions / mines / all lanes** (items 2-4) - IMPLEMENTED (gameplay-3) from
  collision-re's verified spec (`docs/PLAY_COLLISION_SPEC.md`; latch 16,289/16,289, hits 48/48,
  records 74/74, mine-cell bytes 13,260/13,260 exact vs traces): true GTIA-style PF-pixel
  overlap collision (`src/nes/gfx_display_collide.c`, generated `src/collide_art.h`), latch/scan
  `$0CC7` with bucket/record/mine-destroy/burst cells, slots both players; real Mesen probe on
  the port: target hits in lanes 2,1,2,2, 7 mine records, 9 shots expired (old ROM: 8 hits all
  lane 2, 0 records); host parity PASS 340/0. Real-frame/side-by-side and user playtest pending.
- [x] **Title fire/stick gating** (item 5) - IMPLEMENTED: `ob_players_move`/`ob_fire` return when
  `$04C6≠0`, latch zeroed in attract; real-Mesen 300 framed A/Left/Right on title changed only
  attract-sim bytes + music, not ammo/cooldown/reload/player X/SFX/HUD pips.
- [x] **Mine sprite drift** (item 6) - GENERATOR FIXED: `gen_nes_sprites.py build_mine_art()`
  builds the 8x12 mask from the user reference (capsule-end rows 1:1, other rows 0.8x; generator
  asserts mask == reference). Real-frame pixel crop comparison not yet done; user check pending.
- [x] **Bonuses from user follow-up (~13:05)** - closed by the user's final all-green playtest (no dedicated code change recorded; see next section): bonus message
  position, threshold digits 0095 vs Atari 009500, message persists on title, bottom-left artifact.
- [ ] **Pacing regression on the final ROM** (gameplay-3 measured): attract/play idle/fire+right
  PASS, but play fire held has 1 stall/300 and fire+left 3 stalls/150 (frame budget overrun from
  exact collision + mine redraw ~7.8k + ships move). Old ROM passes.
- [ ] Tests stale on final ROM: tests/nes_title_pixels.mjs (play OAM pool), nes_gameplay.mjs,
  nes_play_frames.mjs assume old proxy; smoke/display/flow/replay not re-run on F21ED900; host
  parity PASS. Burst left-edge clip / burst PF latch bits documented residuals.

## USER FOLLOW-UP 2026-12-17 ~13:05 (round 3 screenshots) - bonus message + HUD/title bugs

User screenshots saved at `lead_probe_out/round3_feedback/{user_play_bonus,user_title_after_bonus}.png`
(+ zoomed HUD crops). New open `[ ]` items:
- [x] **BONUS message positioning wrong.**** In play, `NEXT BONUS TIME AT 0095` is drawn left-aligned at
  screen x~0 (NT row 20 cols 0..22, NES y~160). The Atari shows `NEXT BONUS TIME AT 009500`
  (6 threshold digits, not the port's 4: 0095) at the Atari row/columns (see
  `shots/recon/atari_bonus_rank_message.png`; re-derive exact original row/cols and the 32-col
  re-layout). Verify on real frames vs Atari.
- [x] **Bonus-message number wrong (user clarified: NOT the HUD score rows).** The threshold in
  `NEXT BONUS TIME AT 0095` is only 4 digits (from 2 threshold bytes) while the Atari shows the
  full 6-digit BCD threshold `009500` (`atari_bonus_rank_message.png`); verify the value/width
  and display all 6 digits at the correct columns. (The HUD score rows/title values in the
  screenshots are not part of this report.)
- [x] **BONUS message persists on the title/attract** after the round loops back (Atari clears the
  message row on attract INIT / does not show it on the title page). Fix state latch + HUD row
  blanking on return to attract.
- [x] **Stale/corrupt tile artifact below the HUD at bottom-left** (`+--**`-like glyphs) visible in
  both screenshots; identify the row/cells and fix.

May be assigned to a fresh HUD/bonus subagent after gameplay-3 finishes (to avoid conflicting
edits to nes_display.c/nes_hud.c/objects.c).

## USER PLAYTEST 2026-12-17 ROUND 3 (ROM 4D981DD5...) - title bass timbre, collisions, title fire, mine art

User feedback after the round-2 ROM:
1. **Title tune bass "plunks" are noise.** "There are two layers of the tune. Main continues chords
   and underlying plunks. Those plunks are wrong. Should be regular sine wave but are some sort of
   noise." (Pitch is fine; voice 4 bass is currently NES short-mode noise.)
2. **Shots pass through lower-water mines** - "Should be colliding and destroying them."
3. **Shots do not reach upper layers** - "They reach first ship layer (third from the bottom) and
   destroy any ship on that lane if there is one. Regardless if projectile collides with the ship
   or not (if ship is on the left side and shot is on the right side it will still make destroy the
   ship)." (Port uses lane-band hits, not pixel overlap, and consumes the shot at the first lane.)
4. **Nothing except that layer can be hit.** (All ship lanes and mines should be hittable.)
5. **Title screen has shooting logic** - "projectiles are not spawned but missle count in the hud
   are updated as in the gameplay state" when firing on the title. Attract must ignore fire/stick.
6. **Mine sprite drifted from the correct art.** User clarification: the extracted reference
   `assets/atari/extracted/play_objects/mine_16x12.png` is correct; in the actual NES ROM the
   rendered mine drifted a bit from it. Desired on-screen 8x12 mask (the user's `C:\Temp\mine.png`,
   127x190 = zoom of an 8x12 pixel mine): `.######.` / `########` / `########` / `########` /
   `.######.` / `....#...` / `..##....` / `....#...` / `.....##.` / `.......#` / `.......#` /
   `.....##.`. Current ROM (lead check of `lead_probe_out/lead_verify2/final2_play.png`) renders
   rows 0/4 as `..#####.` (leftmost column of the blob lost) - fix the mine rendering/resample/
   strip clipping so the on-screen mine matches the reference at 0.8x, with no drift across
   scroll phases and the 3 wave rows.

Open [ ] items; assigned to fresh round-3 subagents sound-3, gameplay-3, collision-re (lead
verifies). Round-2 items below remain [~] pending the user's playtest except what this feedback
supersedes.

## USER PLAYTEST 2026-12-17 (ROM 8555A55E...) - title visuals CONFIRMED; new feedback

The user ran the final ROM and reported:
- **Confirmed done:** "Right tile sub is fine"; "Title screen visually is ok. Mark all bugs as
  done." Title-music pitch is fine. RNG differences are accepted: "Ignore RNG differences -
  approximation is fine. No point in porting this aspect 1:1."
- **Round-2 items, FIXED 2026-12-17 (new ROM SHA-256 `4D981DD5B04D8795F37C5E42595E547A836DA836A7EE4248648823AFF61DD29C`, 65,552 B, BUILD OK, free RAM 488 B) - [x] pending the user's playtest/listen:**
  - [x] **Title music "jagged", notes rapidly retriggered** - FIXED (sound-2): root cause was
    the driver rewriting `$4003/$4007` on every title step; a `$4003/$4007` write resets the
    NES pulse sequencer phase, restarting both square voices 20x/s (75 writes/113 frames, 73
    with unchanged upper period bits); triangle rewritten every frame; plus the noise channel's
    length counter was never loaded (`$400F=$F8` written while noise was disabled), so the bass
    voice 4 was silent too. Fix: boot enables `$4015=$0B` then loads `$400F=$F8`; APU registers
    are shadowed and written only on change; title leaves pulses enabled/halted in the silent
    half. Verified on the final merged ROM: title gate 848 frames 0 mismatches; write stream
    0.43 writes/frame, 0 avoidable pulse retriggers (0.020/frame, only upper-period-bit
    changes), triangle 6 writes; rendered 2A03 RMS pulse1 7.07 / pulse2 7.07 / triangle 8.80 /
    noise bass 6.93 (was noise 0.000); `tests/nes_sound.mjs` 14/14 PASS (old ROM fails: 75
    avoidable retriggers, 5.64 writes/frame, noise silent). Evidence
    `shots/gates/sound_finish/*lead_listen2_final*`, WAV renders `audio_{title,play}_*.wav`;
    `docs/STAGE6_SOUND.md` §0b. **User listen pending.**
  - [x] **No sound in gameplay (except type-7 super-sub tone)** - FIXED (sound-2): root cause
    was the NES noise channel's length counter = 0 (never loaded after being enabled), so all
    noise-channel voices (shot, boom, ch3) were inaudible; the pulse-1 type-7 tone worked
    because its length was loaded. After the fix on the final merged ROM: play gate 1113
    frames / 0 mismatches, play audibility 1113/1113 frames with expected voice enabled+length,
    noise rendered RMS 6.56 over 289,619 non-zero samples (was 0), WAV `audio_play_*.wav`.
    **User listen pending.**
  - [x] **Gameplay ships too small / lower-water mines wrong tiles+movement** - REWRITTEN
    (gameplay-2; independent Atari ground truth play-re: 16/16 play screenshots reconstructed
    69120/69120 px exact except 2 px; spec `docs/PLAY_OBJECTS_SPEC.md` + assets
    `assets/atari/extracted/play_objects/`). The old model was wrong: `$303B-$303E` are the
    four PMG CLOUD players, not boats. Now: ships = target slots' true multi-tile 64x16 art
    per type (64x16 at 0.8x as 8x16 sprites, spawn sides, 2 px/step cadence by type, inverse
    type-7/9/A, type-7 "SUPER SUB" banner); mines = playfield glyphs B5/B6/B7 in the 3 scrolling
    wave row pairs (rows 13-18, 80-px spacing, 2 px every 4th frame, dirs -1,+1,-1, LMS wrap);
    clouds = 4 PMG shapes at rows 12/16 with 256-frame drift; P0 shots black / P1 gold; play
    switches to 8x16 sprites, title branch untouched (8x8). Real frames
    `shots/gates/gameplay_finish/v2/` (ships by type, mines, clouds, banner, P1 travel, old-ROM
    comparison); aligned play_idle: sub rows 2/1041 ink px, horizon/sky 0; mine rows still off
    by the k-phase residual below. Full suite green on final merged ROM: pacing 300/300/300/
    150/150 all deltas 1, replay play_idle/play_move/play_fire/p2_fire game=0, title-pixels
    26/26, gameplay 22/22, flow 19/19, smoke 5/5, display 13/13, sound 14/14, host parity 340/0.
  - [x] **P1 gold boat horizontal travel limited (~65% right, ~90% left)** - FIXED
    (gameplay-2): root cause was the old sprite mapping using `0.8*state` with the small
    sub offset; the Atari playfield row scroll moves the boat art 2 Atari px per state unit
    (art box x = 2*px - 128, both subs). New mapping X_art(px)=ceil((4*(2*px-128)-2)/5) with
    per-sub art origin/clip; measured with real pad-1 input: gold sub spans the full lane
    (x -16.. -> 152.. -> 216..) at state clamp $37..$C8; real frames `nes_p1_{left_clamp,mid,
    right_clamp}.png`. Both subs affected before (P0 too).
  - [x] **Residuals from session 4 still open unless listed as confirmed below** (title new
    boat families, title rank/high-score baked, collision record/splash, 2P full flow, P/M
    overlay,
    sound approximations). **RNG (G3) closed by user 2026-12-17: approximation accepted.**

## REMEDIATION SESSION 4 2026-12-16/17 - user-reported items addressed; USER PLAYTEST PENDING

Final ROM `roms/seawolf2.nes` 65,552 B, SHA-256 `8555A55E23601F47663BB0E8DD868793D09EFB724FB05F6785BB8D662534F692`.
Lead-verified on real Mesen frames / real POKEY captures; every item below is `[~]` until the user
confirms in play. Checklist: `docs/PLAYTEST.md`; evidence: `shots/gates/{final,title_finish,gameplay_finish,sound_finish}/`;
details: HANDOFF "What was actually wrong", `docs/TITLE_ANIMATION_PLAN.md` §8, `docs/STAGE4_GAMEPLAY.md` §10, `docs/STAGE6_SOUND.md`.

- [x] **Main loop ran at 30 Hz (root cause of the title speed + gameplay/sound timing)** - FIXED:
  120 PPU frames advanced only +60 `game_frames` (attract and play). Now every per-frame delta is 1
  (300 frames attract / play idle / fire held; 150 fire+left/right; `tests/nes_pacing.mjs` PASS).
  Fixes: title OAM builder in asm, play OAM hide-once, HUD scan spread 12 cells/frame, 0.8x
  sprite scaling by shift-add, redraw-on-change. **Title motion confirmed 2026-12-17.**
- [x] **Title right/gold sub tile is off** - FIXED: not a tile index; the 4-palette BG could not
  hold gold+grey, so the right sub is lifted out of the title AND play backgrounds and drawn as
  14 OAM sprites (palette 2, `$3F18`) with gold hull/grey tower/brown trim; left sub unchanged
  (0/4000 px diff). Real frames + `tests/nes_title_pixels.mjs` 25/25. **User confirmed
  2026-12-17: "Right tile sub is fine."**
- [x] **Title ships must move one way only** - FIXED: rows 6-7 and 8-9 right-to-left, rows 10-11
  left-to-right; no reversal/pause; wrap to the same entry side; 0.8 px/frame. Real Mesen
  600-frame motion sampler: 0 anomalies; the old ROM was 30 Hz with reversals. **User confirmed
  title visuals 2026-12-17.**
- [x] **Title animation speed (~0.44 px/frame observation)** - FIXED by the 60 Hz loop fix
  (0.8 px per 30 Hz iteration = 0.4 px/displayed frame before); after: 601 PPU frames -> +600
  `game_frames`, boats 0.8 px/frame. **User confirmed title visuals 2026-12-17.**
- [x] **Gameplay "completely botched"** - PARTIAL: game sprite CHR was GBDK-interleaved
  (all sprites scrambled) -> planar; player boats are now the real 14-sprite left black sub
  (OAM 17..30, palette 3) + right gold sub (OAM 38..51, palette 2) at 0.8x `$308D/$308E` (were
  static BG art + white 8x8 proxies); play BG boat rows masked; shots white/front/y=life-8;
  `$300B-$300D/$300F/$3010` HSCROL counters written; targets slide in from their direction edge;
  sprite x 0.8x mapping; surface boats gold, targets grey, shots/bursts white. Real-input replay
  vs Atari goldens: **RNG-independent state 0 mismatches** in play_idle 410, play_move 610,
  play_fire 710, p2_fire 610, title_option 400, title_select 400, round_idle_expiry 6001.
  `tests/nes_gameplay.mjs` 22/22. Real frames `shots/gates/gameplay_finish/`.
- [x] **Sound "very off"** - REWRITTEN: AUDC decode corrected (shot/boom = 5+17-bit polynomial
  **noise**, not squares; ch3 = 5-bit poly buzz ~1420 Hz; title = 4 pure-tone voices, voice 4 =
  **bass**; triangle period split was ~5x low; ch3 noise rate inverted; ch4 fade; attract re-init
  mute; SFX tables pre-decrement). Real POKEY capture gate: title 849 frames / 0 mismatches
  (4 voices), play 1114 / 0 (old ROM: 1808 / 478); `sound_validate.py --captures` PASS;
  sound-state validation 88,284 B / 0. **User listen pending.**
- [x] **Stale test harness after the rewrite** - UPDATED: flow 19/19, smoke 5/5, display 13/13,
  title-pixels 25/25, gameplay 22/22, pacing PASS, host parity 340/0, palette gates title+play
  PASS; tests write JSON via `tests/robust_json.mjs` (this host rejects direct overwrite of mapped
  files).
- [ ] Residuals still open (details/evidence in HANDOFF "Open / residual"): collision latch
  row-band proxy (record/splash not latched); two-player full round/bonus flow not played by a
  person (Port 2 must be set to NES Controller); title only f1 boat art, no f116/273/279 new
  families or f3555 attract re-init; title rank/high-score text baked (does not update live);
  GTIA P/M overlay residual; documented sound approximations (bass short-mode noise pitches
  5->3, triangle timbre, 15/6 volume scaling, play noise multiplexing, console-hold mute,
  held-START INIT). Target/surface-boat art was replaced in round 2 (see top); RNG G3
  approximation accepted by the user 2026-12-17.

## SESSION 3 2026-12-16 evening (palette/decode/animation) - state at session end

User directives (session 3): gameplay logic completely wrong; sound very off; previous work was
done by a smaller model (do not trust); the lead must orchestrate (DeepSeek subagents) and keep
its context for verification/status only; bring the project to an end. **These were addressed in
session 4 (2026-12-17); see the top section.** The items below are kept as the session-3 record;
the open ones are now `[~]`.

- [x] **Title water gradient / palette** - FIXED 2026-12-16 (real Mesen title+play palette gates
  PASS, `shots/gates/title_anim/palette_{title,play}/`). PPU entry-0/backdrop rule + measured
  Mesen master palette; water 01/11/21 distinct (backdrop 21), sky one orange 17, hills 0A,
  clouds 3D, gold/sun/horizon 27 (0x38 freed), grey 2D, brown 07, black 0D; 10 NES colours.
  Slots `[21,01,0A,27] [21,01,11,2D] [21,0A,17,3D]`, engine `[21,0D,07,2D]`. Details:
  `docs/STAGE3_DISPLAY.md` §12-§13, `PROGRESS.md` 2026-12-16 22:55. User playtest pending.
- [x] **Title skyline/hills per the user's marked-up NES image** - FIXED 2026-12-16: gold
  horizon band (0x27), right hill slopes down mirroring the left, flat orange sky; title real
  frame equals the user's image in rows 32-49 (`SKYLINE_PATCH`, 149 px, both scenes). User
  playtest pending.
- [x] **Display decode: HSCROL +32 px prefetch and sign** - FIXED 2026-12-16: mode-4 DL
  bit-4 rows show `8*LMS + 32 - 2*counter` px, 44-byte fetch. Verified against real Altirra
  end frames (title rows 6-11 15360/15360, play rows 20-23 10240/10240); both scenes
  regenerated (rows 6-11 and 20-23 were 25.6 NES px off before). `docs/ATARI_RE_SPEC.md` §3.3.
- [x] **Title dynamic (ships/boats)** - FIRST PASS 2026-12-16; SUPERSEDED by session 4 (right
  sub sprites, one-way motion, 60 Hz - see the top section). Session-3 record: sprite overlay of
  the three f1 boats (19 tiles, 38 OAM entries 0..37, sprite palette 2 at `$3F18`, front; title
  rows 6-11 baked water only; play hides OAM 17..63).
  - [x] **Ships must move one way only through the screen.** FIXED in session 4 (top section):
    rows 6-7 and 8-9 right-to-left, rows 10-11 left-to-right; no reversal/pause; wrap to the
    entry side.
  - [x] **Right (gold) sub tile is off.** FIXED in session 4 (top section): 4-palette BG could
    not hold gold+grey; the right sub is now 14 OAM sprites (palette 2), left sub unchanged.
  - [x] **Animation speed observation (lead):** FIXED in session 4: the main loop ran at 30 Hz
    (also hit play/sound timing); now 60 Hz, boats 0.8 px/frame.
  - [ ] Residual still open: Atari spawns new boat art at f116/273/279 (visible ~f130/290/320)
    and re-inits attract at f3555; only the f1 art is used.
- [x] **Gameplay completely botched** - RE-DERIVED/FIXED in session 4 (top section; residuals
  listed there).
- [x] **Sound very off** - REWRITTEN in session 4 (top section; user listen pending).

## USER PLAYTEST 2026-12-16 (after the display fixes, ROM built 2026-12-16 ~16:00, commit 591c31c)
The user ran the ROM in Mesen. Title is now closer to the original. Their verdict, verbatim
summarised (details in `NEXT_SESSION.md`):
- [x] **Text layout: title/HUD shifted right and off screen** — TITLE DONE 2026-12-16 (baked re-layout, real frame `shots/remediation/gate_title_v8.png`): SEAWOLF II centred 7-23, LEVEL: 0-5, ADMIRAL 0-6, HIGH/SCORE:/000000 25-30, EPYX 8-23, BALLY/MIDWAY 4-27. HUD RE-LAID-OUT for 32 cols (real frames gate_title_v8/gate_play_v8): row 24 [SCORE] 0-6, [TIME] 13-18 (centred), [SCORE] 25-31 (right edge); row 25 scores 0-7 / 24-31, pips 8-13 / 18-23, timer 15-16. Runtime HUD streams over the masked title scene too (hud_gt_base fixed at boot) and renders black/navy like the title. Black sub fixed 2026-12-16 (see below; real frames gate_title_v9/gate_play_v9). User confirmation pending.
  1:1 text was NOT re-laid-out for the 32-column NES screen). Title and subtitles must be
  **centered**; `LEVEL: ADMIRAL` should be moved somewhere else; HUD must be **squeezed and
  reorganised** to fit the screen (currently right-hand SCORE/score and part of BALLY/MIDWAY
  are cut off at the 32-column nametable edge; measured: Atari text spans cols 2-37 title,
  3-37 HUD).
- [x] **Black (left) sub is the wrong sprite / inverted colours, weird outline.** FIXED
  2026-12-16, real frames `shots/remediation/gate_title_v9.png` and `gate_play_v9.png` (user
  playtest pending): the left sub now renders as a solid black hull with brown/grey trim, like
  the Atari. Cause: ANTIC mode 4 is a FIVE-colour character mode — screen-code bit 7 switches
  the `11` pixel pattern from PF2 to PF3=COLPF3 (`$D019`, never written by the game; OS VBI
  loads it from shadow `$02C7` = `$00`). The sub art ($B8-$C0, the left-hand boat row) is
  drawn with those codes; the decoder treated bit 7 as a pixel complement and mapped the
  art to PF2 (`$2A` gold), producing the inverted gold outline. Live proof: capture sub
  colours are `$00/$04/$24/$98` (no `$2A`; pixel-identical to the normal boat art $38-$40
  except every gold pixel is black); disabling P/M DMA (GRACTL=0) leaves the sub unchanged
  (so it is playfield, not PMG); per-scanline GTIA walk shows COLPF3=`$00` always.
  Fixes: `tools/analyse_display.py` (mode-4 fifth-colour rule; `INIT` gets PF3=`$00`),
  `tools/gen_nes_display.py` (engine palette [fill, ink, e1, e2] no longer picks the ink
  colour in top2 and reserved engine palettes are eligible for cells the picture cover
  cannot complete, so the shared 16x16 cells keep the black hull + brown trim). Regenerated
  title+play, build OK 65,552 B, all checks green (see PROGRESS 2026-12-16).
- [ ] **Gameplay is completely botched** — everything about it is wrong (the user's words).
  Gameplay code (`src/game.c`, `src/objects.c`) has not been touched since the stop (3d2f9a9);
  the previous "gameplay wrong" report stands unresolved. Needs the deep-dive in
  `NEXT_SESSION.md` §3.

## USER FOLLOW-UP 2026-12-16 20:05 (title screen: next task BEFORE gameplay; info in NEXT_SESSION §0)

- [x] **Title water gradient / palette.** FIXED in SESSION 3 (2026-12-16 evening; see the
  SESSION 3 section above). Original report: User: "find palette which would replicate water
  gradient from atari". Atari water is 3 bands: 0x94 (0,72,157) rows 45-82, 0x96 (0,110,197)
  rows 83-130, 0x98 (42,136,224) rows 131-215. NES currently: 0x94 -> NES 28 (teal), 0x96 and
  0x98 both -> NES 17 (sea) so the gradient collapses. Two verified causes: (1) the NES PPU
  renders palette index 0 as the universal backdrop $3F00, but the generator puts per-cell
  colours at entry 0 (palettes 1/2) -> the real frame loses the flat 0x36 sky band and the
  green hills (shown as backdrop sea); render_scene.py repeats the mistake. (2) the
  Atari->NES nearest-colour table is not Mesen's palette. Plan: fix the cover to keep entry 0
  = backdrop (1 backdrop + 4x3 = 13 colours), choose 3 water blues measured in Mesen, update
  render_scene.py + the real-frame check. Details/evidence in NEXT_SESSION §0A.
- [x] **Title is dynamic on the Atari; NES title is a static bake.** FIRST-PASS FIX in SESSION 3
  (2026-12-16 evening; sprite overlay; open user-reported issues in the SESSION 3 section above).
  Original report: User: "ships and boats
  are scrolling through the playfield and water waves are moving". Verified: only the three
  top row-pairs (visible rows 6-7, 8-9, 10-11 = y 48-95, surface boats + wave/ripple art)
  move; rows 6-9 scroll left ~1 px/frame, rows 10-11 right; counters $3008[0..2] cycle every
  2 frames with LMS +-1 on wrap; everything else static. Port title has no scroll strips
  (scroll_variants 0); the play scene's pre-shifted strip mechanism is the model. Details in
  NEXT_SESSION §0B.

- [x] **G0-1 (2026-12-16, remediation) Flat blue screen / screen offset follows PPU writes.**
  Real Mesen frame was a uniform blue field. Root cause: the hand-written NMI
  (`src/nes/nes_nmi.s`) wrote `$2006` for the HUD ring and upload chunks and never restored
  the PPU scroll/address latch. Fix: write `$2006,0 $2006,0 $2005,0 $2005,0` at the end of
  every NMI. Verified in the real frame: title renders (`shots/remediation/fixed_title.png`),
  scroll `(0,0)`. User playtest pending. [remediation]
- [x] **G0-2 (2026-12-16, remediation) Play scene was the title picture.** Generated from
  `play_idle f0`; frame 0 still has the title display-list page. Regenerated from `play_idle
  f1`. Real play frame now has the play layout (`shots/remediation/v3_02_after_start.png`);
  still sparse (display decode gap below). [remediation]
- [x] **Display decode incomplete (confirmed 2026-12-16).** The decode of the play frame
  misses boats/submarine/sun/clouds and flattens the hills; `compare_display.py` reports
  84-87% while the art is absent (`shots/remediation/cmp_play_f0.png`, `cmp_play_f1.png`).
  Title decode is partial too. Needs a from-scratch decode against the real Altirra captures
  before any display gate can pass. **Update 2026-12-16:** the sub/boat rows are resolved
  (mode-4 fifth colour PF3; see the black-sub entry); the remaining decode gap is the GTIA
  player/missile overlay on the surface-boat rows (4 players at HPOSP `$303B-$303E`,
  SIZEP=0, shapes `$341C/$351C/$3620/$3720`, COLPM `$0C/$0C/$0E/$0E` → `$2A` at DLI2; live
  on/off diff = ~500 px in rows 13-92 of the title). Not needed for the sub fix. [remediation]
- [x] **HUD text garbled at play** in the real frame after the play-scene regeneration (left
  column glyphs). Check HUD glyph base/CHR layout (`nes_hud.c`, `gd_play_chr`). Fixed
  2026-12-16: `hud_gt_base` is set for both scenes (title boot + `begin_scene_upload`), the
  HUD rows are masked whole-row in both scenes and the 32-col layout streams over them; real
  frames `gate_title_v9.png` / `gate_play_v9.png` show clean SCORE/TIME/score/pips. User
  confirmation pending. [remediation]
- [x] NES picture rendered as monochrome stripes/garbage on exact emulators (user report
  2026-12-16: Mesen + FCEUX both showed horizontal stripes; every harness gate so far read PPU
  *RAM* or model composites, and this host's MCP screenshot path is untrustworthy, so nothing
  caught it). Reproduced live via MesenCE-MCP (stable capture of the broken frame). Two root
  causes, both fixed:
  1. **PPUCTRL pattern-table select inverted.** `nes_disp_init` left GBDK crt0's
     `shadow_PPUCTRL = $88` (NMI + `PPUCTRL_SPR_CHR`): background patterns fetched from CHR
     `$0000` (sprite art + zeros) and sprites from `$1000` (scene art) - the reverse of the
     upload plan (scene/glyph CHR at `$1000`, sprite CHR at `$0000`). `nes_upload.c`'s comment
     misread PPUMASK bit 4 as the BG selector; the BG selector is PPUCTRL bit 4
     (`PPUCTRL_BG_CHR`). Fix: `nes_display.c:nes_disp_init` sets
     `shadow_PPUCTRL = NMI|PPUCTRL_BG_CHR` ($90) and writes `PPUCTRL` directly.
  2. **Scene palette chunks declared the wrong bank.** `gd_title_pal`/`gd_play_pal` live in the
     bank-1 `gfx_display_*.c` files, but `UP_PAL_TITLE`/`UP_PAL_PLAY` passed `bank = 0`, so the
     NMI read fixed-bank bytes at the `$8000`-window addresses: `$3F04-$3F13` came out uniform
     garbage and the whole picture lost its colours. Fix: bank field 1 in
     `src/nes/nes_upload.c`.
  Verified after rebuild: PPUCTRL reads back BG=$1000/OBJ=$0000, palette RAM equals the source
  tables, sprites hidden in attract, scroll 0; full suite green (smoke 5/5, display 13/13,
  gameplay 21/21, flow 18/18, sound 14/14, host parity 340 frames / 0 mismatches); ROM
  SHA-256 `026DFC7D...`. User confirmation in their own Mesen/FCEUX window pending.
  Note: the MCP screenshot path on this host remains unreliable for pixel evidence (uniform/
  sliced frames); state readbacks are the trustworthy gate here. [post-handoff]

# FEATURES

- [x] Stage 4: playfield-explosion RECORD path not latched (implemented in round 3 with the true collision/record model; user final playtest green) in the port (`src/objects.c`
  `ob_collision_scan`): the Atari's `$3095-$309C` latch is GTIA missile/player-vs-playfield
  pixel overlap; goldens show latch=8 frames without records and record-creating frames whose
  shot-life values do not reduce to a row band, so the 4b row-band proxy cannot reproduce it
  faithfully. Record arrays/blit/SFX stay in place for Stage 5 once the geometry is recovered
  (candidate: per-column playfield pixel map of rows 13-18 + target X overlap, from Altirra).
  Hits/score work without it. [stage4]
- [x] Stage 4 display: regenerated play scene (from `play_idle 0`) renders the HUD text rows on
  a dark background (that golden frame's HUD rows sample dark); sky-band palette coarseness and
  sprite-proxy targets as in `docs/STAGE3_DISPLAY.md` §6. ~~Stage 5 HUD reflow should fix both.~~
  **HUD rows fixed 2026-12-16** by the Stage 5 NMI upload path (`nes_flow.mjs` HUD checks pass
  against live state); palette coarseness/sprite-proxy targets remain as documented limits.
  Pending user playtest confirmation. [stage4/stage5]
- [~] Gate G2: input map D14 implemented as provisional (pad0 A/START/SELECT/B, pad1 A/arrows);
  user confirmation pending. Controller-2 path is source- and host-parity-verified but could
  **not** be driven live: MesenCE-MCP `mesen_input_override` exposes port 0 only
  (`docs/STAGE7_REPORT.md` §3). User two-player playtest (`docs/PLAYTEST.md` §E) is the
  end-to-end confirmation. [stage4/stage7]

### 2026-12-16 - Stage 4 built, not play-tested (user handoff)

ROM `roms/seawolf2.nes` (65,552 B). Lead re-ran the automated checks: build OK (no warnings),
host parity 340 frames 0 mismatches, gameplay test 21/21 PASS on a fresh Mesen. The
playtest checklist is `docs/STAGE4_GAMEPLAY.md` §7: boot->attract, START->play, hold
RIGHT/LEFT (move + clamps), hold A (33-frame cadence, 4-shot magazine, reload lock, target
bursts), SELECT/B = last-player/level, idle ~99 s -> round end -> attract (best kept), START
again -> fresh round. Known gaps at this stage: no on-screen score/time digits (HUD/message
rows from state are Stage 5), no sound (Stage 6), targets drawn as sprite proxies, no
splash/record path (latch bit-3 GTIA geometry not yet reduced to a rule), D14 input map
provisional (G2 open). Status: [~] playtest pending.

- [x] Stage 5: NES HUD text rows (score/time/ammo/rank/message) do not render. State side is
  ported and RAM-verified; the write path is blocked: GBDK's VRAM transfer buffer is
  `$0100-$01FF` = lower half of the hardware stack (`gbdk/lib/nes/global.s`), so deep call
  stacks destroy queued bytes mid-drain (probe C4); mixing a scene burst with small per-tile
  queue writes corrupts the whole transfer (probe C5); raw `PPUADDR`/`PPUDATA` writes from
  main context never reach the panel in this MesenCE-MCP build (probes D/D1/E). Probes in
  `tests/chrprobe/`, matrix in `docs/STAGE5_FLOW.md` §3. Candidate fixes listed there.
  **Fixed 2026-12-16** (playtest pending): own NMI upload path (`src/nes/nes_nmi.s`,
  `nes_upload.c`, `nes_hud.c`) bypasses the GBDK queue entirely; two further render bugs
  found while verifying (scene map chunk overwriting mid-upload HUD tiles; queue-based
  palette/sprite path + wrong pattern-table base) also fixed — record in
  `docs/STAGE5_FIX_NOTES.md`. `nes_flow.mjs` 18/18 incl. the six re-enabled HUD checks.
  [stage5]
- [x] Stage 5: record/splash latch — decision: **no software rule derived**; the goldens are
  contradictory (8 latch frames without records vs record-creating frames whose shot-life does
  not reduce to a row band), so guessing would violate "do not guess". Residual: needs an
  Altirra capture of the GTIA collision registers per frame around record events to derive
  the geometry (per-column playfield pixel map). Record arrays/blit/SFX remain in place,
  un-latched. [stage5]

- [x] Stage 6: sound implemented - title tune + all four in-play effects on the 2A03
  (`src/nes/nes_sound.c`, hooks in `nes_boot.c`; details + real test output in
  `docs/STAGE6_SOUND.md`). `tests/nes_sound.mjs` 12/12 on the built ROM. Pending: user
  LISTEN pass per the checklist in `docs/STAGE6_SOUND.md` §6 (title tune incl. the dropped
  4th voice, START->mute, shot zip, boom fade, ch3 buzz, ch4 tone). Known approximations
  (G4 compromises) listed in §7. [stage6]

# STAGE 7 NOTES (2026-12-16, regression/polish pass - no new bugs found)

- [ ] Note: dense-window CPU work grew from ~12.0k (Stage 4 profile) to **~24.8k
  cycles/frame** (Stage 7 profile: Stage 5 HUD per-frame 76-cell scan ~6-7k + Stage 6 sound
  step + NMI path); 60.1 fps held with ~17% headroom (budget 29,780). Not a defect - recorded
  so a future feature doesn't spend the remaining headroom blind. First optimisation target
  if needed: `hud_update` (rescan-all-cells -> change-driven). Evidence:
  `docs/STAGE7_REPORT.md` §4, `build/stage7/profiler_dense.txt`.
- Full suite re-run on the final ROM, all green: smoke 5/5, display 13/13, gameplay 21/21,
  flow 18/18, sound 14/14, host parity 340 frames / 0 mismatches. No fixes were required in
  Stage 7. Playtest checklist: `docs/PLAYTEST.md`.
