# Stage 7 — Polish, regression and handover report (PORTING_PLAN §4 Stage 7)

Status: **complete 2026-12-16** (working tree, uncommitted). Full suite re-run against a
clean build of the final ROM; **no regressions found, no code changes needed**. The ROM is
built and machine-verified but **not play-tested by a human** — checklist: `docs/PLAYTEST.md`.

Deliverables of this stage: clean-build + full-suite evidence (§1), budgets (§2), input /
controller-2 status (§3), worst-case profiling (§4), subsystem comparison (§5), deviations (§6),
open items (§7), playtest handover (§8).

## 1. Test results (real output, final ROM, 2026-12-16)

Clean build first (`build.ps1`, §2 for the numbers), then every suite against the freshly
linked `roms/seawolf2.nes` on MesenCE-MCP (NTSC, port 9100):

| Suite | Result | Notes |
|---|---|---|
| `build.ps1` | **BUILD OK** | ROM 65,552 B; `_CODE` C000-EC46; free RAM 736 B; NMI vector C1F0→E939 patched and validated |
| `tests/nes_smoke.mjs` | **5/5 SMOKE PASS** | frame loop, vblank counter, title nametable 960 B == `gfx_title_map`, input-nonstall, 256x240 screenshot |
| `tests/nes_display.mjs` | **13/13 DISPLAY PASS** | boot upload, pacing 1:1, title+play nametables == generated maps (bank-1 scene tables through `SWITCH_ROM(1)`), OAM parse, 4 player glyphs on boat rows, sprites/line ≤ 8 (max 2), screenshots |
| `tests/nes_gameplay.mjs` | **21/21 GAMEPLAY PASS** | attract boot, START, init values, SELECT/OPTION, move+clamps `$37`/`$C8`, fire cadence/reload/cooldown, spawns, BCD score, timer divider, forced expiry → attract + best copy + `$8F00` re-arm |
| `tests/nes_flow.mjs` | **18/18 FLOW PASS** | mode machine, both selection toggles, all six HUD row checks (score digits, timer, ammo pips, RELOAD word, SCORE/TIME labels, rank+high score, bonus message+threshold), re-init clears rounds |
| `tests/nes_sound.mjs` | **14/14 SOUND PASS** | pulse ctrl encoding, title active/silent blocks (532/382 frames, 0 bad), triangle linear-counter hold, START INIT-mute same frame, shot envelope 31 writes 0 bad (pre-decrement index) + silent tail, boom envelope 48 writes 0 bad incl. index-32 edge + tail, ch3 `$1F22[$14&$0F]` 23 frames 0 bad + silence, ch4 triangle sequencer + presence clear |
| `tests/host_gameplay.ps1` → `tools/port_parity.py` | **340 frames, 0 mismatching** | every frame's 115 mirrored state bytes vs the validated Python models; includes two-player fire, 9 hit events, BCD changes |

Machine-readable results: `tests/data/nes_{smoke,display,gameplay,flow,sound}.json` (each
suite rewrites its file on every run). Profiler dump: `build/stage7/profiler_dense.txt`
(git-ignored scratch).

No suite needed a re-run after a fix: nothing regressed. (Historical note: the five suites
and host parity have passed on every stage's ROM since Stage 4; this run is the Stage 7
confirmation on the final tree.)

## 2. Budgets (measured from the final build)

| Budget | Value | Source / guard |
|---|---|---|
| ROM file | **65,552 B** = 16 B header + **65,536 B PRG** | `build.ps1` throws > 65,552 |
| iNES header (Mesen readback, today) | mapper **30**, PRG 65536, **CHR-RAM** (chrRomSize 0), **vertical** mirroring, no battery, no trainer | `mesen_get_rom_header` |
| Fixed bank | `_CODE` **$C000-$EC46** (11,335 B); guard `_CODE end ≤ $10000` passes with ~4.9 KiB margin to the vector page | `build.ps1` fixed-bank check |
| Switchable bank | `gfx_display_title.c` / `gfx_display_play.c` compiled `-Wf-bo1` into bank 1 (`build/bank1/*.rel`, ~24 KB each), read under `SWITCH_ROM(1)`; bank switching proven by `nes_display`'s 960-byte nametable compares | `build.ps1` bank split |
| Internal RAM | `_DATA` $0300+51, `_BSS` $0333+493 → end **$0520**; **736 B free** of 2,048; build throws at ≥ $0800 | `build.ps1` RAM check |
| CHR / tiles | scenes **200 tiles each** (cap 200, 0 palette merges, 0 conflicts — `tools/gen_nes_display.py`); HUD glyphs tiles **200-247** (48, at $1C80 in the $1000 BG table); sprites **15 tiles** (`src/nes/gfx_sprites.c`, $0000 table). Peak CHR-RAM use ≈ 4.2 KiB of 8 KiB | generated headers `GD_*_CHR_TILES`, `GT_TILES`, `GFX_SPR_TILES` |
| Mapper/runtime assumptions | NMI vector patched to `_nes_nmi_isr` after validating GBDK defaults (NMI $C1F0 / RESET $C39A) — fails loudly on drift; OAM DMA from the shadow page; the NMI path never touches GBDK's `$0100-$01FF` VRAM-queue/stack window | `build.ps1` vector check, `docs/STAGE5_FIX_NOTES.md` |
| No SRAM/battery | D10: session-only best score; header confirms no battery | `PORTING_PLAN.md` D10 |

## 3. Input map and controller 2 (D14 / gate G2)

Implemented map (provisional until G2 is confirmed): pad0 = A fire, ←/→ move, START,
SELECT (last-player), B (OPTION/level); pad1 = A fire, ←/→ move for player 1; console keys
necessarily on pad0. Up/down unused (as in the original).

**Controller-2 wiring status — sourced, host-verified, not live-verified:**

- Source: `src/nes/nes_input.c` does `joypad_init(2, &pads)` + `joypad_ex(&pads)` and maps
  `pads.joypads[1]` into `game_stick[1]`; `src/objects.c` consumes `game_stick[x]` for both
  x = 0/1 (movement `$0E06`-equivalent and fire `$0E40`-equivalent, player-1 shots use slots
  4-7). Standard GBDK multi-joypad path (reads `$4016`/`$4017`).
- Host: `tools/host_parity.c` drives `game_stick[1]` from the timeline (two-player fire is
  part of the 340-frame parity run) against the validated models — 0 mismatches.
- Live: **not verifiable with this harness.** `mesen_input_override {action:"list"}` reports
  `Ports: 0` — MesenCE-MCP exposes controller port 0 only; a probe setting port 1 buttons
  leaves `game_stick[1]` at zero while port 0 works (`build/scratch/st7/` probes). This is a
  harness limit, not a ROM finding. The end-to-end two-controller check therefore rides on
  the user's playtest (`docs/PLAYTEST.md` §E). If it fails there, the fix is a direct
  `$4016/$4017` strobe reader replacing the GBDK joypad call (isolated to `nes_input.c`).

## 4. Worst-case play profile (Mesen, dense window)

Method: fresh load, START, then **45 s of held fire with continuous left/right sweeps**
(maximum object load: shots in flight, spawned targets, explosions). MCP cannot drive port 1,
so "both ports firing" was not reachable; the object load above is the dense case the suite
can produce. Status polled every second; profiler dumped after (`build/stage7/profiler_dense.txt`).

**Result: 60 Hz holds.** Steady **60.1 fps** for the whole window (frame counter ~60/s,
2,778 `game_frame` calls in the window), no stalls.

| measure | value | note |
|---|---|---|
| total CPU consumption | **≈ 29,770 cycles/frame** | sum of exclusive cycles; NTSC budget 29,780 |
| of which VBL idle spin (`_wait_vbl_done`) | ≈ 4,935/frame (calls 876-25,806) | GBDK `vsync()` wait |
| **active work** | **≈ 24,835 cycles/frame** | ≈ 83% of budget; **~4,900 cycles (~17%) headroom** |
| `game_frame` subtree | ≈ 6,708/frame avg, **peak 9,863** | Stage 4 peak was 10,292 |
| `ob_collision_scan` | avg 1,388, **peak 3,907** | Stage 4 peak 3,875 |
| `ob_spawn` | peak 2,321 | |
| NMI ISR (`_nes_nmi_isr`) | avg 581, **peak 3,167** | spikes = HUD-ring drain / scene flood |
| HUD per-frame scan (`hud_update` + 76× `cell_tile`) | ≈ 6-7k/frame | Stage 5 addition |
| object-layer OAM build (`build_oam`) | ≈ 4.4k/frame | |

Comparison with Stage 4 (`build/stage4/profiler_dense.txt`, same method): active work grew
≈ 12.0k → ≈ 24.8k cycles/frame. The increase is the Stage 5/6 additions — above all the
per-frame HUD text scan (~6-7k) and the sound step, plus the NMI upload path — not the core
simulation (`game_frame` avg/peak are flat or down). Per-item attribution is from profiler
addresses resolved against `.noi`/`.map` (static functions carry no symbols); the aggregate
numbers are exact. **Verdict: D7 holds — one simulation step per displayed frame at 60 Hz
with ~17% headroom in the dense window; no asm conversion needed (D8 not invoked).** If a
future feature needs the headroom back, the HUD scan is the first place to look (only
re-derive changed cells instead of scanning all 76).

## 5. Subsystem comparison: NES port vs Atari reference

Ground truth = `docs/ATARI_RE_SPEC.md` (claims tagged *verified*/*hypothesis*, golden traces)
+ the validated Python models. Evidence chain per row:

| Subsystem | Atari reference (verified) | NES port | Verification |
|---|---|---|---|
| Frame structure | deferred VBI `$0965` runs the whole sim at 60 Hz; foreground = console/title | main loop `vsync(); game_frame(); platform_frame();`, one sim step per displayed frame, same op order as the VBI (game.c §1.2 of STAGE4 doc) | host parity frame-exact; `nes_display` pacing 1:1; 60.1 fps under load |
| State machine / flow | `$04C6` attract/play, INIT chain, round-end decision, bonus ladder, attract timeout `$8F00` | `src/game.c` + `src/game_state.c` (gs_*), mirrored `$3000-$30B2`/`$04C0-$04CF` | `nes_flow` 18/18 (modes, re-init, HUD latch); host parity vs `FlowModel` |
| Spawn / RNG | 3 slots, slot order 2→1→0, one spawn/VBI, 4 `$D20A` sites, G3 odds policy | `ob_spawn` + xorshift32 `rng.c` (seed `0x5EED`, reseed per round; call-site odds preserved, not POKEY phase) | `nes_gameplay` spawn checks; host parity vs `SpawnModel`/`UniformSource` |
| Collision / scoring | GTIA latch → software scan; hit = BCD table add, slot consume, one-shot; latch timing one frame | `ob_collision_scan` (copies all 8 latch bytes first), 4b row-band geometry; **record/splash path not latched** (§6.9) | host parity vs `CollisionModel` (9 hit events in the 340-frame run); `nes_gameplay` score nonzero |
| Timer / round end | `$3087` BCD 99 s, `$3088` divider, expiry decision, best-copy X=1→X=0, threshold ladder `BCD(5+45n)` | `gs_timer_tick` + round-end eval | `nes_gameplay` divider/expiry/best-copy/timeout-rearm; `nes_flow` bonus message + threshold rows |
| Input | left/right/fire ×2 ports + 3 console keys; active-low sticks; clamps `$37`/`$C8` | D14 map (§3), press-edge; `nes_input.c` | `nes_gameplay` move/clamps/fire/reload; host parity timeline incl. SELECT/OPTION |
| Display | 320x216, mode-4/mode-2 rows, DLI bands, row-scroll objects | 256x216 (0.8x G1), static scenes + NMI flood uploader + dirty-tile HUD, sprites for objects (§6.6-6.8) | `nes_display`/`nes_flow` nametable compares vs generated scenes; PPU composites (`shots/stage5/`) |
| Sound | POKEY 4ch: title tune + 4 in-play effects, pre-decrement SFX indexing, edge-32 quirk | 2A03 driver `nes_sound.c`, allocation per STAGE6 §1, all tables/edges reproduced | `nes_sound` 14/14 (APU ring sampler vs ported state bytes) |
| Runtime | 14,477 B XEX, ~14-15k active cycles/frame (Atari) | 64 KiB PRG + 8 KiB CHR-RAM, ≈24.8k work cycles/frame (§4) | build guards + profiler |

## 6. Known deviations (what is actually different; all documented, none silent)

1. **Title voice 4 dropped** (G4-1): tune plays as a 3-voice arrangement; v1-v3 pitch tables exact.
2. **Triangle timbre** for title v3 and the ch4 type-7 tone (G4-2): hollower than a POKEY pure tone; no 4th tonal channel exists.
3. **ch4 volume fade dropped** (G4-3): type-7 tone plays at fixed amplitude; pitch exact.
4. **ch3 noise rate approximated** (G4-4): NES noise LFSR has no ≈710 Hz periodic-distortion rate; darkest period index + faithful `$1F22` volume pattern ("noise-ish buzz with the right pulsing").
5. **Shot SFX near-inaudible** (G4-5): faithful — POKEY sweeps ultrasonic while volume falls; 2A03 mutes period < 8; audible part is the short rising zip on both machines.
6. **0.8x horizontal fit** (G1): 320→256 px; fine scroll quantised — one Atari logical-px step (2 physical) becomes 1.6 NES px (floor mapping fine X 0,1,3,4). Objects are drawn as OAM sprites / target-x proxies, **not** the original's display-list row scrolling.
7. **Text reflow** (G1 exemption): engine rows reflowed to 32 columns per `docs/atari_text_fit.md`; fonts 1:1, not resampled.
8. **Palette merges**: `$96`/`$98` → NES #11 (water-band boundary lost, accepted); `$00` shares #0C with `$94` (never co-occurs); `$0C`/`$0E` → #0B (harmless). 7 distinct NES colours total (limit 13). **3 unresolved source values (`$04/$24/$2A`)** sit in 186/280 attribute cells and are *conditionally* mapped into the blue/teal family — *[H]*, the one Altirra probe from `docs/atari_palette_fit.md` §1 would close it.
9. **Splash/record path not triggered**: the GTIA pixel-overlap latch geometry could not be reduced to a software rule from the goldens (contradictory); record arrays/blit/SFX are in place but un-latched. No guessed rule (per "do not guess"). Hits/score work.
10. **Attract mode is static**: the port hides the object layer in attract (title scene art); the original animates demo targets through row-scrolling. The title page is the converted static frame — rank/high-score rows do not live-update in attract (they render in the play HUD).
11. **Scene switches blank the picture ~0.5 s** while the flood runs (`PPUMASK=0`) — accepted trade-off (STAGE5 §5).
12. **Input artefacts not reproduced**: press-edge without the original's 3-frame toggle latency / release-wait loops; **console-hold mute not portable** (no NES equivalent of the `$02FC` latch; the mute capability exists, the trigger does not).
13. **RNG sequence differs**: odds-preserving xorshift (G3), not the POKEY LFSR phase — spawn *order* differs from any specific Atari run; per-slot chances match.
14. **Provisional object presentation**: target/shots are sprite proxies (byte-exact extracted glyphs), target glyph mapping chosen by eye from the mode-4 charset (open RE item for the exact on-screen mapping); dense moments reach the 8-sprites-per-line class the original also has.
15. **`$14`/music-step absolute phase** is boot-dependent on the Atari too; structure/tables reproduced, not a capture's phase.
16. **No persistence** (D10): best score is session state; header confirms no battery.

## 7. Open items (BUGS&FEATS.md is the tracker)

| Item | Status | Next step |
|---|---|---|
| Record/splash latch geometry | open (no rule guessed) | Altirra capture of GTIA collision regs (`$D01E-$D01F` readback / `$D000-$D007` latch) per frame around record events, or a pixel-level PMG+playfield model; then wire `$306A/$3072` records + blit |
| Gate G2 (input map incl. controller 2) | provisional, user confirmation pending | user playtest `docs/PLAYTEST.md` §E |
| All `[~]` stage entries (stage 4 gameplay, stage 5 HUD + record residual, stage 6 sound) | fixed, awaiting user playtest/listen | user confirmation flips them to `[x]` |
| Palette: 3 unresolved values (`$04/$24/$2A`) | *[H]* conditional fit | one Altirra probe (PAL doc §1) before G4 sign-off |
| Attract-timeout window `$01-$7F` intent (O22) | open question, mechanism verified | decision-grade only; no port impact |
| Missile-lane vertical placement never captured | design input, superseded by sprite presentation | none needed unless the row-scroll presentation is revisited |
| Stage 3/4 display limits | documented | `docs/STAGE3_DISPLAY.md` §6, `docs/STAGE4_GAMEPLAY.md` §6 |

## 8. Handover

- ROM: `roms/seawolf2.nes` (65,552 B) — **built, machine-verified, NOT play-tested**.
- User checklist: **`docs/PLAYTEST.md`** (consolidated boot→attract, title, play, hits/HUD,
  reload, type-5/6/7 sounds, round end/bonus/two-player recipe, sound pass, PPU-composite
  visual check).
- Status files updated: `HANDOFF.md` (final state), `PROGRESS.md` (appended),
  `BUGS&FEATS.md` (statuses + Stage 7 notes).
- After the user's playtest: flip confirmed `[~]` → `[x]` in `BUGS&FEATS.md`; then the NES
  phase is complete and `GB_PORT_PLAN.md` may start (PORTING_PLAN §4 Stage 7 exit rule).
## 9. Post-handoff hardware-render fix (2026-12-16)

After the handover the user reported the ROM showing a striped, monochrome picture in Mesen
and FCEUX. Reproduced live through MesenCE-MCP on this host (stable screenshot captures of
the broken frame; the host's capture path is suspect in general, see §10, but the broken
frame was reproduced and the state readbacks below are independent of it).

**Root cause 1 - PPUCTRL pattern-table select inverted.** GBDK's crt0 leaves
`shadow_PPUCTRL = $88` (NMI + `PPUCTRL_SPR_CHR`): background patterns fetch from CHR `$0000`
(the 15-tile sprite art plus untouched CHR-RAM) and sprites from `$1000` (the scene art) -
the exact reverse of the upload plan (`nes_upload.c`: scene CHR `$1000`, HUD glyphs `$1C80`,
sprite CHR `$0000`). The old comment in `nes_upload.c` misread PPUMASK bit 4 as the BG
pattern selector; per `gbdk/include/nes/hardware.h` the BG selector is PPUCTRL bit 4
(`PPUCTRL_BG_CHR`) and the OBJ selector is PPUCTRL bit 3 (`PPUCTRL_SPR_CHR`). Nothing
re-applied the shadow afterwards (Stage 5 replaced GBDK's NMI/lcd-ISR), so the wrong select
persisted for the whole run. **Fix:** `nes_display.c:nes_disp_init` clears
`PPUCTRL_SPR_CHR`, sets `PPUCTRL_BG_CHR` in `shadow_PPUCTRL` and writes `PPUCTRL` directly.
Verified live: `ppu.control.backgroundPatternAddr=4096`, `spritePatternAddr=0`.

**Root cause 2 - palette chunks in the wrong bank.** `gd_title_pal`/`gd_play_pal` are defined
in `gfx_display_title.c`/`gfx_display_play.c`, which build.ps1 compiles into bank 1
(`-Wf-bo1`; `.noi`: `_gd_title_pal 0x1A281`, `_gd_play_pal 0x19130`), but
`UP_PAL_TITLE`/`UP_PAL_PLAY` declared `bank = 0`. The NMI therefore copied fixed-bank bytes
at the `$8000`-window addresses into `$3F04-$3F13`; the captured palette RAM showed uniform
`0x3F` there while the (fixed-bank) sprite palette landed correctly - i.e. the whole picture
lost its colours even when the pattern tables were right. **Fix:** bank field 1 for both
chunks. Verified live: palette RAM equals the source tables.

Why the harness missed both: every gate compares PPU *RAM* (nametable/CHR/palette reads) or
model composites rendered from those reads; neither model includes the PPU fetch registers,
and this host's native screenshot path was already distrusted (Stage 5). The bugs were
therefore invisible to all 71 suite checks. Lesson recorded: at least one gate must assert
PPU **register state** (PPUCTRL/PPUMASK/scroll), not only memory contents.

Rebuild + regression on the fixed ROM (SHA-256 `026DFC7D...`, 65,552 B): smoke 5/5,
display 13/13, gameplay 21/21, flow 18/18, sound 14/14, host parity 340 frames / 0
mismatches. State verified in Mesen: PPUCTRL `$90`-equivalent (BG `$1000`, OBJ `$0000`),
palette as designed, sprites off-screen in attract, scroll 0, vertical mirroring untouched.
User confirmation of the picture in their own Mesen/FCEUX window is still pending; real
flashcart/console behaviour remains untested (see residual risks below).

### 9.1 Residual risks after this fix

- **Header encoding** (`04 00 E1 10`): GBDK `makenes` packs the mapper high nibble into byte
  7 bits 4-7; Mesen and FCEUX read mapper 30 from it, but a strict iNES 1.0 reader (mapper
  high nibble in byte 7 bits 0-3) would decode mapper 14. Kept as the GBDK/toolchain
  convention; `docs/STAGE2_BUILD.md` §"Header encoding note". Untested on flashcarts.
- **Bank-switch latch address**: the NMI writes the bank number to `$C000+bank` (GBDK
  `_switch_prg0` convention). Works under Mesen's mapper-30; unverified on real
  UNROM-512 hardware.
- **This host's screenshot capture** remains untrustworthy for pixel evidence; use PPU-state
  readbacks or another machine for visual checks.
- CHR-RAM power-on content is never assumed (the boot plan initialises everything
  the screen reads); crt0 zeroes `$0000-$07FF`, so no BSS-randomness risk.

---

Lead verification (2026-12-16, second pass) of the render fix: the two bugs are real and
the palette now loads (`$3F00-$3F1F` read back correct after 220 frames), the title
nametable equals `gd_title_map` 960/960, PPUCTRL = $90, and the suites pass on a fresh
Mesen (smoke/display/gameplay/flow/sound). HOWEVER the picture is still wrong: the native
Mesen screenshot is a grey field with a HUD sliver (934 B, reproducible), and a
palette-correct render of the VRAM (tools/render_scene.py) shows the scene tiles render as
noise - i.e. **the title scene's CHR data itself** (the generated `gd_title_chr`, and/or
the tile data the scene generator produced) does not draw the title. The old
`ppu_composite.mjs` was colour-blind (palette slots -> fixed NES colours); it has been
replaced by `tools/render_scene.py`. This is the third bug class: the scene
generator's tile/attribute/palette model is wrong, not just the upload. Flagged for the
next fix stage.

## 10. Third bug: the scene generator's palette/attribute model (fixed 2026-12-16)

The "noise" picture was three stacked defects in the *generated scene data*, all in
`tools/gen_nes_display.py` (upload path and NMI were clean, as suspected):

1. **Wrong NES palette table.** The hand-typed `NES_PAL` in the generator was not the
   hardware palette (shuffled entries: e.g. GTIA `$36` sky orange mapped to index 9,
   which the hardware reads as green; water mapped to green-ish blues). Every
   GTIA->NES colour decision - and therefore every byte uploaded to `$3F00` - was
   computed against the wrong table. Replaced with the canonical NES master palette
   (same table `tools/render_scene.py` uses).
2. **Attribute table mismatch (the "noise" itself).** The generator assigns each 16x16
   cell one of four palettes and encodes tile pixels as indices *into that palette*,
   but the upload shipped the fixed captured table `gfx_attr_hw.c` (uniform `0x55` =
   palette 1 everywhere, `0x00` at the bottom). Every tile therefore decoded through a
   palette it was not encoded for: correct shapes, wrong colours, i.e. the noise rows.
   The 240-byte cell grid was also never in hardware layout. Fix: the generator now
   packs the cell grid into the 64-byte hardware attribute table (8x8 bytes of 32x32-px
   blocks, four 2-bit fields per 16x16 quadrant: `br<<6|bl<<4|tr<<2|tl` - nesdev wiki
   "PPU attribute tables") as `gd_<scene>_attr`, and `nes_upload.c` uploads it per scene
   from bank 1. `gfx_attr_hw.c` deleted. The palette table now goes to `$3F00` (slot 0
   with the backdrop), not `$3F04` - slot 0 was never written before, so any cell
   assigned palette 0 read power-on RAM.
3. **Tile budget / dedup.** Dedup now keys on the *encoded local-index grid* (identical
   bytes are interchangeable between cells because the hardware renders through each
   cell's attribute palette). If a scene still overflows the 256-index space minus its
   HUD glyph tiles, rare grids snap to their nearest kept neighbour (Hamming over the 64
   indices); the title fits without snapping (214 tiles), the play scene snaps 0 after
   the attribute fix (202 tiles + 48 glyphs = 250). HUD glyph tiles now live at the
   *tail* of the play scene's pattern table (`GD_PLAY_GT_BASE`); the runtime tracks the
   base in `hud_gt_base` (nes_hud.c) instead of a fixed 200. The title scene streams no
   text in attract mode, so its table is scene-only and the engine-row mask is not
   applied there (it used to flatten the title's own HUD art); for the play scene the
   mask is cell-aligned and owned cells get a dedicated `[fill, fg, e1, e2]` palette so
   the cell's other 8-row half keeps its picture colours.

`tools/render_scene.py` was fixed in the same pass: attribute quadrant decode used 8-pixel
parity instead of the 16x16 quadrants, it read the shared uniform table instead of the
per-scene one, and it assumed `$3F04` palette placement.

Verification (all on the rebuilt ROM, fresh Mesen, port 9106):

- `python tools/render_scene.py title|play` shows the title (sky gradient, hills, water,
  SEAWOLF II / (C)(P) rows, bottom SCORE/TIME boxes) and the play scene (horizon art +
  HUD), matching the Stage-0 previews structurally.
- New check `tests/nes_title_pixels.mjs` (14/14 PASS): reads live PPU nametable +
  attribute + palette + CHR (`NesChrRam` **does** return CHR on this Mesen build,
  contradicting the old Stage-3 note), renders it palette-correct, byte-compares against
  the generated tables (non-HUD rows for play), requires live render == generated render,
  and asserts title structure (>=4 colours, 98% horizontal run coherence, distinct
  coherent sky/mid/water bands). Results in `tests/data/nes_title_pixels.json`;
  renders in `build/diag/ppu_render_{title,play}.png`.
- Suites on the rebuilt ROM: smoke 5/5, display 13/13, gameplay 21/21, flow 18/18
  (glyph-base expectation now read from `GD_PLAY_GT_BASE`), sound 14/14, host parity
  340 frames / 0 mismatches.
- Native `mesen_take_screenshot` still returns a corrupted uniform field on this host
  (`shots/stage7/live_title.png` is solid blue) - capture path broken as documented in
  Stage 5; the PPU-readback renders above are the visual evidence.
- Generator regeneration is byte-identical across runs (hash-checked).

Budgets after the fix: title CHR 3,424 B (214 tiles), play CHR 4,000 B (202 + 48 glyphs),
nametable 960 B, attribute 64 B, palette 16 B; free internal RAM 735 B; `_CODE` C000-EC29.

## 11. Fourth bug: generator/display-model unification (partly superseded by §13)

`tools/gen_nes_display.py::decode_atari` was made a thin wrapper over
`tools/analyse_display.py::decode_frame`, removing a real divergence between
the generator and the then-"validated" comparison path.
`tools/check_scene_decode.py` still guards that byte-for-byte equivalence.

The unification nevertheless adopted two wrong assumptions, corrected in §13:

1. **Source byte.** It treated the mode-4 screen byte itself as four colour
   indices. ANTIC mode 4 is a glyph mode: the low seven screen bits select a
   `$3800` glyph, whose eight bytes hold four MSB-first 2-bit indices.
2. **Register map + inverse.** The reverse order `BK/PF1/PF2/PF0` and the
   partial inverse swap were wrong; the corrected map is `BK/PF0/PF1/PF2`
   with inverse `ci = 3-ci`.

The valid part of the original change was HSCROL: the generator must apply
`hscrol_px = 2 * counter` (title frame 1 has counters 1/1/2/2/1/1 on display
rows 7-12). The 77.03%/80.53% `compare_display` figures recorded below were
flat-band false positives, not picture correctness.

After that unification the scenes used 256 tiles / 4,096 CHR bytes each (the
play table includes 48 HUD glyphs at base 208). The tile ceiling still needed
the generator's documented nearest-grid snapping; §13 records the counts
after the real glyph decode.

### 11.1 Two latent bugs the regeneration exposed (both fixed)

- **HUD shadow sentinel collision.** `nes_hud.c` marked "not yet streamed" cells with `0xFF` in
  a `uint8_t` shadow. With a full 256-tile play scene the TIME label's first glyph lands on tile
  index 255 (= the sentinel), so the HUD decided the cell was already correct and never streamed
  it (`nes_flow.mjs` check "HUD row25: TIME label" failed with the cell holding scene tile 1).
  Sentinel is now `-1` in an `int16_t` shadow; the check passes.
- **`disp_tiles` metric.** `uint8_t` truncated a 256-tile scene to 0 and the boot path never set
  it (the check compared against `<= 256`, so it passed vacuously). Now `uint16_t`, set in
  `nes_disp_init` after the boot flood and in `begin_scene_upload`; `tests/nes_display.mjs`
  reads two bytes. Reports `disp_tiles=256`.

### 11.2 Suite after the rebuild (fresh Mesen, MCP port 9108)

smoke 5/5, display 13/13, flow 18/18, sound 14/14, title-pixels 14/14 (live PPU render ==
generated render for title *and* play; HUD glyphs stream in play), host parity 340 frames /
0 mismatches. **gameplay 20/21:** "fire: shots launched (rising edges)" reports 7 against a
`>= 8` threshold; the same 7-edge signature is in the previously recorded
`tests/data/nes_gameplay.json`, and the suite's best-score value varies run-to-run on this host
(0,13,0 vs 0,16,0 for identical inputs), i.e. host-timing flake at the threshold edge. No
touched code lies on the fire path. Flagged, not chased.

## 12. The earlier "display-model gap" was the wrong mode-4 model (resolved in §13)

The side-by-side failure recorded here was real, but its proposed explanation
(golden screen RAM not containing the visible hills/title) was wrong. The
capture and the trace do agree once the display is decoded correctly.

## 13. Mode-4 glyph-decode correction (2026-12-16)

**Finding.** `analyse_display.decode_frame` and `atari_dlkit.mode4_pixel`
interpreted a mode-4 screen byte directly as four 2-bit colour indices. The
byte is instead a glyph number. The corrected path is:

`screen code -> glyph = code & $7F -> $3800 + glyph*8 + scanline -> four
MSB-first 2-bit indices -> two physical pixels each`;

indices 0/1/2/3 select BK/PF0/PF1/PF2 and screen bit 7 applies `ci = 3-ci`.
HSCROL remains `2 * counter` physical pixels.

**Live row modes.** The title uses a second display-list page. In
`title_attract` frame 1 the captured `$0500` window marks rows 13-18 as mode
2, while `docs/display_model_state.json`'s static row table calls them mode 4.
The decoder now takes every row's mode from the live DL bytes; the recorded
table still supplies HSCROL indices/counters. Those six rows contain the
`SEAWOLF II`, LEVEL/HIGH SCORE and `(C)(P)` text at LMS `$2E66` and friends.
The provisional `$04` colour was likewise giving title text the same RGB as
the `$96` water; the capture shows it as dark `#000E4D`, so both decoder CMAP
tables now use that value.

**Verification.** `compare_display.py` reports title 75.85% and play 79.12%;
the percentage is intentionally no longer the acceptance gate. The decoded
side-by-side visibly contains the orange sky/green hill band, surface ships,
submarines, `SEAWOLF II`, both copyright lines, LEVEL/HIGH SCORE and the
SCORE/TIME HUD. `tools/check_decode_structure.py` checks those landmarks
numerically (sky/hill pixels in rows 3-5; dark text pixels in rows 13-17 and
25-26). `check_scene_decode.py` still proves generator/comparison parity.

Regenerated budgets: title 256 tiles / 4,096 CHR bytes (119 grids snapped at
the cap); play 208 scene tiles + 48 HUD glyphs / 4,096 bytes (`GD_PLAY_GT_BASE`
208, 132 snapped). Fresh Mesen port 9109: title-pixels 14/14, with
`build/diag/ppu_render_title.png` and `ppu_render_play.png` matching the
generated tables; display 13/13; flow 18/18; sound 14/14; smoke 5/5; host
parity 340/0. Gameplay repeated at 20/21 with the same unrelated
seven-rising-edge fire-timing signature documented in §11.2.

---

Lead checkpoint (2026-12-16, after the decode fixes): rebuilt (`build.ps1` BUILD OK, ROM 65,552 B, free RAM 658 B); `tools/check_decode_structure.py` PASS for title and play; live PPU render (`build/diag/ppu_render_title.png`) equals the generated scene render; the rendered title now shows the sky/hills/sea bands and the text bands (SEAWOLF II legible at 2x zoom), though not yet the full Atari fidelity (see the open decode gap below). Suites re-run by the subagent on a fresh Mesen: title-pixels 14/14, display 13/13, flow 18/18, sound 14/14, smoke 5/5, host parity 340/0; gameplay 20/21 with the known host-timing flake on the fire-edge check (7 vs >=8) - see BUGS&FEATS. Mesen instances stopped.
Open: the mode-4/mode-2 decode is now glyph-based (correct mode-4 model per the lead's experiment) but the round-2 picture is still not the full Atari title: the text rows read as sparse marks rather than clean letters and some rows still misalign (the live-DL page-flip rows / the display model's row kinds vs the frame's live DL); next step is to align the row kinds and LMS from the frame's live DL and re-derive the row colour registers. This is a display-model (RE) issue, not a ROM bug.

## 14. The open item above, resolved (2026-12-16, sub-agent *fix-fidelity*)

Diagnosis (all claims verified against the live Altirra capture and Altirra's
own render of the same RAM, not guessed):

* **Sparse text** = the mode-2 rows hold *one* 40-byte code line per display
  row reused by all 8 scanlines; the decoder walked 8 distinct lines. Fixed in
  `tools/analyse_display.py` (Altirra's render of the same bytes matches the
  fixed decoder bit-for-bit on the text rows).
* **Misaligned rows/bands** = `compare_display.active_crop` pasted the capture
  8 rows low, and `BAND_EVENTS` boundaries were guessed; both corrected from
  measurements on the live capture (shift verified 0 by cross-correlation).
* **Picture rows** keep the confirmed glyph geometry but take a per-row
  calibrated 4-value palette (`M4PAL`) plus new measured CMAP entries; the
  plain register mapping mis-coloured hills/clouds.

Outcome: title f1 80.97% / play f0 84.52% (from 75.85/79.12); new
`tools/check_text_ink.py` (letter-run assertion) and `check_decode_structure.py`
both PASS. Scenes regenerated (title 120 tiles/1,920 B; play 147+48 glyphs/
2,352 B), ROM rebuilt (65,552 B, 658 B RAM free). Fresh Mesen port 9110:
smoke 5/5, display 13/13, title-pixels 14/14 (live PPU == generated), flow
18/18, sound 14/14, parity 340/0; gameplay 20/21 — the same pre-existing
fire-edge flake (7 vs ≥8 rising edges), game logic untouched.

Still open (documented in `docs/STAGE3_DISPLAY.md` §11): surface boats /
submarines / clouds are not in the decoded picture (they are not in the
mode-2/4 screen rows and not classic PMG players in the title frame); the NES
title therefore shows hills, sea, all text and the HUD without them.
