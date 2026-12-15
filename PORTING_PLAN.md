# Atari 8-bit *Seawolf II* to NES - Porting Plan

> **Phase 1: NES only** (user, 2026-12-15). Game Boy work comes after NES and gets its own plan.
> Tools: GBDK-2020 v4.5.0 (`lcc -mmos6502:nes`), MesenCE-MCP for the NES, AltirraBridge (NTSC)
> for the Atari ground truth.
> Current state and next step: `HANDOFF.md`. History: `PROGRESS.md`.
> Rule of this plan: nothing about the game is assumed. Facts come from the XEX or live
> Altirra captures; anything still unknown is marked **TBD (survey)** and resolved in Stage 1.
> Choices that belong to the user are **gate G#**; at a gate the work stops and asks with evidence.

## 1. Scope and working decisions

| # | Decision | Basis / status |
|---|---|---|
| D1 | Phase 1 is the **NES** port. Game Boy work waits until the NES port is complete. | User, 2026-12-15 |
| D2 | Goal: **as faithful as possible**. Logic, data and sound are recovered from the Atari binary and verified against the running original; no guessed values. | `AGENTS.md` |
| D3 | **Atari coordinates and timing stay the game logic's language.** Only the draw/sound layers convert to NES units. This protects validated Atari behaviour and leaves the door open to the later GB phase. | Proposed |
| D4 | One shared source tree behind `src/platform.h`; shared files branch on `__SDCC_sm83`. Only the NES is built in phase 1. | `AGENTS.md` |
| D5 | The game's **physical 320x216 raster is fitted to the NES 256x240 screen by horizontal 0.8x scaling and vertical 1:1** (32x27 NES cells, at 256x216). Details and alternatives in section 3. | Decided 2026-12-15 (G1): 0.8x accepted for gameplay art/sprites; fonts/text are 1:1 and fitted into 256 pixels; widening the gameplay area with 1:1 sprites is deferred until after the user playtests and calls for it. |
| D6 | Use the **default GBDK-2020 NES mapper and CHR-RAM** as the baseline. A custom NES runtime (`-no-crt`, own `crt0`/NMI) is allowed if the raster work needs it. **MMC3 or any other mapper change is not pre-approved.** | Decided 2026-12-15 (G0): option A, default mapper/CHR-RAM with no per-frame raster kernel; MMC3 not approved. |
| D7 | **60 Hz** game logic, matching the Atari's one-update-per-frame structure. Do not silently drop to 30 Hz; any exception needs measurements and the user. | Proposed |
| D8 | Non-critical code stays C. Atari 6502 routines may be carried over as NES 6502 assembly where speed or exact behaviour needs it, each in its own function and checked against its validated model/Atari trace. | `AGENTS.md` |
| D9 | **RE order:** whole-game survey first, then deep RE + validated Python model for a subsystem just before it is ported. | Proposed; follows Road Race |
| D10 | **No battery save.** The XEX is a self-contained game; the high-score table is session state. No SRAM, no mapper change for saving. | Proposed; confirm in Stage 1 that no persistence exists |
| D11 | Sound is realised on the **2A03 APU**; Atari POKEY values come from live captures in real play, including distortion bits. No extra audio hardware. | `AGENTS.md` / proposed |
| D12 | The user runs playtests. The agent builds a ROM, states that it is built but not play-tested, and hands over exact repro steps. | `AGENTS.md` |
| D13 | No commits. Work on `main`; risky experiments use `experiment/...` branches only. | `AGENTS.md` |
| D14 | Proposed NES pad mapping: **A = fire**, **B = OPTION/level**, **START = START**, **SELECT = SELECT/last player**; D-pad left/right only (up/down unused in the original); controller 2 drives player 1; console keys necessarily sit on controller 1. | Proposed; gate G2 |

The NES phase does **not** promise extra features. Any addition is a separate user request and must not change the recovered Atari behaviour.

## 2. What is known now (recon, 2026-12-15)

This is a survey of the XEX and a few live Altirra captures, not the finished spec. Each item
is *verified* from the binary/live state unless marked otherwise.

### 2.1 XEX, load, and runtime structure

- `xex/Seawolf II.xex`: 14,477 bytes, SHA-256 `70ab562278a5f3216961924775b1b7fa2b5e90eada204e3e645a05f8a3914603`.
- One load segment `$6380-$9C00` and a 2-byte run segment `$02E0-$02E1` = `$6380` (entry).
- The code at `$6380` is a relocator. It copies **56 x 256 bytes** from `$6400-$9BFF` to
  RAM `$0400-$3BFF`, then jumps to `$0600`. The XEX byte at `$9C00` is not copied.
  The working game image is therefore at `$0400-$3BFF`; `assets/atari/extracted/mem_0400_3BFF.bin`
  is that image, and `docs/atari_disasm_0400.txt` is its linear base-`$0400` disassembly.
- Preliminary memory use: code/state/tables in `$0400-$1FFF`; a mode-2 character set at `$2000`
  (at least a 1 KB 8x8 font area); display/screen data around `$25xx-$2Fxx`; game variables at
  `$3000-$30B2`; player/missile graphics at `$3300-$37FF`; a mode-4 character set at `$3800`.
  These bounds are to be completed in Stage 1.
- **Frame structure:** gameplay is the deferred VBI routine at `$0965` (installed through
  `SETVBV` with `A=7, X=$09, Y=$65`); it reads the collision latches, runs the whole simulation
  and exits through `XITVBV ($E462)`. The foreground loop at `$0788` waits for `RTCLOK`,
  handles the console keys, screen-copy flags and title music; it does not run the play
  simulation. The game also uses `VDSLST=$14A7` at boot, `VVBLKI=$C00C` (OS default), and the
  display list in RAM at `$051F`, which the code modifies while it runs.
- The image also contains **unreachable legacy code** around `$1998-$1AA4` (an old disk-loader
  / menu path that calls `DSKINV` and is not reached from the XEX entry). Stage 1 marks such
  code and does not port it. Only `SETVBV`/`XITVBV` are on the live OS-call path; no keyboard,
  CI/O or SIO use was found in play.

### 2.2 Screen and display list

- Active screen: **320x216 physical pixels**, 40 character cells across by 27 rows, on the
  NTSC raster. The display list has 3 blank rows (24 lines), 20 mode-4 rows (160 lines) and
  4 mode-2 rows (32 lines): total 216 lines. The text rows are at display-list rows 19/20 and
  25/26; the rest is the 4-colour picture.
- **Mode 4** is 40 columns of 4-colour characters: each cell is 4 *logical* pixels wide, 8 high,
  each logical pixel two Atari colour clocks wide, so a cell occupies 8 physical pixels and the
  40 columns still span 320 physical pixels. The mode-4 picture therefore has 160 logical pixels
  across the 320-pixel raster. **Mode 2** is 40 columns of 8-pixel-wide, 2-colour text and has 320
  logical pixels across.
- Character bases are switched during the frame: mode-2 rows use `$2000`, mode-4 rows `$3800`;
  a DLI handler writes `CHBASE` (`$D409`) mid-frame. High bit (`$80`) of screen codes appears to
  select inverse/inverted glyphs (still to be pinned down exactly, per mode).
- The display list at `$051F` has **13 DLI flags** per frame. The DLI chain is re-armed through
  tables around `$15B8/$15C6`; handlers run at different bands. They write, among other things:
  - `COLPM0-3` (`$D012-$D015`), `COLPF0-2` (`$D016-$D018`), `COLBK` (`$D01A`);
  - `CHBASE` (`$D409`);
  - `HSCROL` (`$D404`) from the array at `$3008`;
  - `HPOSP0-3` (`$D000-$D003`) for PMG multiplexing.
  The static tables contain at least 11 Atari colour values (`$2A,$24,$04,$00,$36,$38,$3A,$3C,
  $94,$96,$98`) across the picture bands.
- **Moving objects are drawn by scrolling rows, not by separate software pixels.** A helper
  (`$1277`) is called with object indices (targets 0-2, player rows 7-8, and indices 3-5 from
  the `$0B36` path). It moves selected mode-4 display-list LMS pointers by one byte and keeps a
  per-object `$3008,Y` counter 0-3; DLI handlers copy those counters into `HSCROL`. Since one
  mode-4 byte is 4 logical pixels (8 physical), this gives smooth horizontal movement on those
  rows in 1-logical-pixel (2-physical-pixel) steps. 16 display-list rows have the HSCROL bit.
  The exact object-to-row/CHBASE/event map, how much of each row's background moves with the
  object, and the per-frame schedule must be recovered by trace before the display model is
  written.
- **Preliminary tile inventory** (one title frame, one play frame, decoded at the cell grid
  under the current inverse-bit assumption):
  the title has 37 distinct 8x8 source cells and about 41 distinct 8x8 cells after the proposed
  0.8x horizontal resample; the play frame has 20 and about 27. A 256-entry NES BG pattern table
  therefore looks sufficient at first, but all states, animated glyphs, digits, and the mode-2
  font must be counted in Stage 1 before this is treated as settled.
- Raw captures and decoded reference data from this recon live under
  `assets/atari/runtime/boot/`: screenshots, hardware state, display list and RAM dumps.
  `docs/atari_disasm_linear.txt` is the disassembly of the pre-relocation `$6380` image.

### 2.3 Flow, input, and gameplay state (first survey)

- `$04C6` is the mode flag: **1 = attract/idle** (boot), **0 = play**. In attract the title tune
  `$086A` plays and the game timer does not tick; **[corrected 2026-12-15 by
`docs/atari_models.md` RNG/spawn §2: attract DOES spawn and move demo targets through the
same spawn system]**; the VBI also copies a
  12-byte strip into `$053A`. The boot screen is the high-score/rank page (`HIGH LEVEL ... SCORE`,
  `ADMIRAL 000000`, the 1983 EPYX and BALLY/MIDWAY copyright lines, `SCORE TIME SCORE`,
  `000000 !!!! 99 !!!!`).
- **START** (CONSOL bit 0, active low) sets `$3001` and clears `$04C6`. The foreground loop then
  jumps to `$0612`, which zeroes the live scores (`$04C0-$04C5`, not the best score
  `$04C8-$04CA`) and starts/restarts play. START during play restarts the game the same way.
- Play timer: `$3087` is BCD seconds (initialised to `$99`, displayed at `$05BC`); `$3088` counts
  frames 0-59 and decrements `$3087` each second. On expiry the game compares each player's
  score with the BCD bonus threshold `$30AE/$30AF`: if neither qualifies, `$04C6` becomes 1
  (attract); if at least one qualifies, it prints "NEXT BONUS TIME AT ", raises the threshold
  by `$45`, sets the timer to `$30` and continues. The captured no-score round returned to
  attract at 00. The exact bonus/rank/stage flow still needs live confirmation.
- A separate 16-bit timeout `$04CD:$04CC` = `$8F00` frames also counts down every frame and
  forces a return to `$0600`/attract through the DOSVEC vector. *(Stage 1 verified 2026-12-15:
  the foreground restarts as soon as the high byte is `$01-$7F`, so from the `$8F00` init the
  effective timeout is 4,096 frames ≈ 68 s, not 10.2 minutes; see `docs/atari_symbols.md` §5.1.)*
  Do not confuse it with the `$3087` timer.
- **SELECT** toggles `$04C7`, the last-player index (0/1). It selects the joystick, trigger, HUD
  score row and high-score row used. **OPTION** toggles `$04CE`, the level: 0 = `ADMIRAL`,
  1 = `ENSIGN`. It selects alternate screen/display data, spawn cadence (`frame & 3` vs
  `frame & 7`) and animation update rate.
- Controls are only **left/right**, **fire**, and the console keys. No up/down, keyboard or
  other input is read. Joystick bits are active-low on `$0278+Y`; fire is `$0284+X`.
- Scores are BCD: three display bytes per player around `$04C0-$04C5` (player 0 uses
  `$04C0/$04C2/$04C4`, player 1 uses `$04C1/$04C3/$04C5`); only the first two are updated, so
  the effective score is 4 digits shown as 6. The best score lives at `$04C8-$04CA`.
- Firing/reloading: each player has a 4-shot ammo index (`$3041/X`, wraps), a `$20`-frame
  cooldown (`$3043/X`) and a `$98`-frame reload lockout (`$303F/X`). A `"RELOAD"` string exists
  at `$1233` but has no code reference; the lockout is the behaviour to port.
- Objects: three target slots (`$3045-$3047`, types 1-7 live, 8-10 hit animations, 11 respawn)
  and eight shot/explosion slots (`$3023-$302A` Y, `$302B-$3032` X). Targets are playfield
  character objects; the shot/explosion slots are PMG (section 2.4). Target spawning, values,
  movement, explosions and scoring are partly mapped and become spec in Stage 1.
- The play simulation runs in the deferred VBI; the foreground only does console-edge,
  title/presentation and menu work. The NES must therefore keep its NMI short and run its
  simulation in the frame loop, with display updates buffered for vblank.

### 2.4 PMG and collision

- Player/missile graphics are enabled (`GRACTL=$03`), base `$3000`. Player shape pages are
  `$3400-$37FF`; missiles are `$3300-$33FF`. Four static one-line 8x8 player glyphs are copied
  from `$0945/$094D/$0955/$095D`; four missile lanes carry two-bit shot shapes. The eight
  shot/explosion slots use those four missiles and apparently the spare player lane for slots
  4-7 (live confirmation needed). Targets are drawn as playfield characters, not PMG.
- The game writes `HPOSP0-3` from `$303B-$303E` and `HPOSM0-3` from `$302B-$302E` each frame;
  DLI `$1453` rewrites `HPOSP0-3` from `$302F-$3032` mid-frame. Whether this is a two-band
  multiplex or another trick must be traced. The NES has eight sprites per scanline: four
  player glyphs plus four missile lanes fit exactly **if** the DLI use does not add more
  simultaneous objects.
- GTIA collision latches are read once per frame (`$D000-$D007` into `$3095`, then `HITCLR` at
  `$D01E`). The collision loop (`$0CC9-$0D7B`) buckets each flagged slot; it marks target hits,
  adds the target's BCD value, starts a hit animation/explosion, and uses playfield colour-3
  collisions for the explosion entries. On the NES this must be reproduced in software from the
  same shape masks, positions and playfield pixels, preserving the one-frame latch timing. The
  exact mapping of the eight read latches to the missile/player slots is still a live-check item.
- Sprites use the screen's colour changes; Atari player colour is set through `COLPM0-3`
  (`$D012-$D015`) by the DLIs. NES sprite-palette assignment and any raster-time palette
  changes are part of the display design.

### 2.5 Sound and randomness

- POKEY has four channels. **Title/attract:** `$086A` plays four pure-tone voices from 32-entry
  pitch tables `$08C1/$08E1/$0901/$0921`, with distortion/volume values `$A6/$A4/$A4` and a
  changing volume on channel 4 (`$A1-$A7`), in 128-active/128-silent blocks. **In play:**
  channel 1 is the shot noise (volume 8 -> 0), channel 2 the target-hit explosion noise
  (volume 15 -> 0), channel 3 periodic noise while a target of type 5/6 is present, and channel
  4 a pure tone while the special slot-1 target (type 7) is present; all are stepped from the
  VBI at the original update rate. Complete trigger/timing verification and the exact effect
  list still come from **live captures in real play**, not the attract screen.
- The 2A03 has only three tonal channels and one noise channel: the title wants four pure tones
  and play can need two independent noise effects plus periodic noise and a tone. The channel
  allocation is a real Stage 6 design task; any unavoidable compromise is reported at G4.
- POKEY `RANDOM` (`$D20A`) is read at exactly four spawn sites (`$0C0F`, `$0C1D`, `$0C30`,
  `$0C87`): a `>= $FC` gate, a `&7` type choice, a bit-7 test for the special slot and a sign
  choice. The exact POKEY counter phase depends on cycle timing, not just call order.

### 2.6 Measured CPU load

AltirraBridge instruction profiler, default play after START with no input, 300 frames:
- total 8,960,400 cycles = **29,868 cycles/frame** at the Atari clock;
- 4,817,340 cycles (53.8%) are spent in the two-instruction frame poll at `$078A/$078C`;
- the remaining **~13,800 cycles/frame** cover the deferred VBI, DLI handlers, game logic,
  sound and object updates.

The NES 2A03 has essentially the same clock and 29,780 cycles/frame. This is encouraging, but
the Atari lets ANTIC fetch the display for free while the NES must spend CPU on VRAM/OAM/
raster work. Stage 0 must measure the real NES frame, and the profiler must later sample denser
play (firing, high object count, bonus/rank messages, two-player flow), not just this one path.

## 3. Hardware mapping and display approach

### 3.1 Screen geometry

The Atari screen is 320x216 physical pixels with 8x8 physical character cells. The NES screen
is 256x240. The proposed mapping is:

- horizontal: `x_nes = floor(x_atari * 4 / 5)` (physical 320 -> 256, 0.8x), vertical: 1:1;
- 40x27 Atari cells become a 32x27 NES cell grid (256x216), placed in 27 of the 30 NES rows
  with the remaining rows as border. The exact top/bottom offset is a `config.h` constant;
- the whole image, including mode-4 and mode-2 rows, is resampled at the **physical-pixel**
  level, not character by character. Each 8x8 output tile therefore covers 10 source physical
  pixels and can straddle two Atari cells. Tile conversion must work on the decoded picture/state,
  and dynamic cell changes must dirty the affected output tiles (and their neighbours).

This fit is a proposal because the game mixes 160-logical-pixel mode 4 with 320-logical-pixel
mode 2 text. At 0.8x the mode-4 picture is enlarged 1.6x per logical pixel, mode-2 text loses
one column in five, and the smooth 2-physical-pixel row scroll becomes a 1.6-NES-pixel step.
Those are the main things gate G1 must judge with real screenshots, not arithmetic.
Alternatives (1:1 cropping with panning, a 240-pixel-wide 0.75x fit, or per-mode treatment) are
worse for score/ammo visibility or for consistency; they are recorded here as fallbacks, not
plans.

### 3.2 Mapping table

| Subsystem | Atari 8-bit (observed) | NES port (proposed) |
|---|---|---|
| ROM / load | 14,477-byte XEX; relocator copies 14 KB to `$0400-$3BFF` | Code/tables/screen data from ROM; static art in CHR-RAM/ROM; game state in 2 KB WRAM. No mapper change without G0. |
| Screen | 320x216 physical; 40x27 cells; mode 4 (4-colour, 4 logical px/cell) + mode 2 (2-colour, 8 px/cell) | 256x216 (0.8x horizontal, 1:1 vertical), 32x27 BG cells, 4 BG palettes + 4 sprite palettes. G1/G4. |
| Character art | `CHBASE $2000` (mode 2) and `$3800` (mode 4), switched by DLI; 8x8 cell glyphs, inverse bit | Extract glyphs/screen data from Atari; compose the source raster, resample 0.8x and retile into NES CHR-RAM. CHBASE switching is compiled into per-row tile data, not emulated. |
| Object rows / scrolling | Moving targets and player rows use selected display-list row pointers moved by 1 byte + HSCROL 0-3 (smooth 1-logical-pixel steps); 13 DLIs/frame | Bring those per-row horizontal offsets into the NES as per-band fine X scroll. Candidate methods: a short timed raster kernel after the NMI (own `crt0`/NMI), pre-shifted tile/CHR variants for the animated rows, or a mapper IRQ only with G0 approval. |
| Raster colours | DLI writes `COLBK`, `COLPF0-2`, `COLPM0-3`; several bands; at least 11 colour values | Map to NES colours. Use the 4 BG palettes / 4 sprite palettes and 16x16 attributes where grouping allows; otherwise raster palette writes or a documented nearest-colour compromise (G4). |
| PMG objects | 4 player glyphs (8x8 one-line shapes) + 4 missiles (2 bits); 8 shot/explosion slots, the extra slots apparently in the spare player lane; hardware collision latches; DLI repositions | Scale shapes and X through the same 0.8 transform; prepare OAM entries for the simultaneous subset; software collision from masks/positions with the same latch timing. Check the 8-sprites/line limit and DLI multiplex; if not enough, separate by Y bands or raise G4. |
| Playfield collisions | GTIA hardware: PMG vs playfield, PMG vs PMG; latch read then `HITCLR` | Software mask/position collision derived from the same displayed pixel shapes, not a guessed bounding box. Validated against the Atari latch trace. |
| Timing / frame | 60 Hz; simulation in the deferred VBI; foreground presentation loop; 13 DLIs/frame | 60 Hz tick in the main frame loop with a short NMI (OAM/VRAM/raster setup). Do not equate loop calls with frames; use elapsed ticks. |
| Input | Joystick ports 0/1 (`$0278`), fire (`$0284`), START/SELECT/OPTION console keys; only left/right + fire | Proposed: A fire, B OPTION, START/SELECT as themselves, D-pad left/right only (D14); controller 2 drives player 1. Confirm at G2. |
| RNG | POKEY `RANDOM` `$D20A` reads in spawn logic | A software generator with the same call-site odds/bit tests, or a POKEY-equivalent LFSR/phase policy; decide at G3. |
| Sound | POKEY 4 channels: title tune + in-play effects, distortion bits in `AUDC` | 2A03 pulse 1/2, triangle and noise; channel priority and effect mapping after live captures. |
| Save | No disk/file code found; high scores are screen state | No SRAM/battery. If Stage 1 finds persistence, stop and raise a gate. |

### 3.3 Display architecture

The plan is **not** to emulate ANTIC. Stage 1 produces a Python display model that turns Atari
screen memory, display-list pointers, DLI/palette/HSCROL state, PMG data and scroll state into
a 320x216 colour-index reference frame. That model is checked against Altirra screenshots. The
NES renderer implements the same visible rules directly:

1. static converted tiles/nametable per screen (mode-4 picture, mode-2 text, HUD digits);
2. dirty-tile updates when an Atari cell or digit changes (plus neighbours, because of the 0.8x
   resample);
3. per-frame sprite positions/shapes in a shadow OAM, scaled from Atari PMG coordinates;
4. the small set of raster events needed for scrolling rows and any palettes that do not fit
   the four background palettes.

Those per-row object scrolls are the only known reason a mid-frame raster change is definitely
needed. The palette and PMG-position changes may be bakeable into tiles/OAM or may also need
raster time; Stage 1 must quantify them. If the timed-kernel approach cannot hold a 60 Hz frame
on the default mapper, the measurements go to gate G0 before any mapper change is considered.

## 4. Stages of phase 1

Each stage ends with: the target ROM built where applicable, budgets printed, tests run,
`HANDOFF.md` and one `PROGRESS.md` entry updated, and a user playtest checklist once something
is playable.

### Stage 0 - Feasibility measurements and display spike

Goal: turn the estimates into measured NES numbers and settle the frame structure.

1. Extend the Atari profile to representative play: idle play, firing, dense objects, bonus/rank
   messages, timer expiry, title/attract, both player indices; record cycles/frame and DLI
   counts. Record which raster rows actually scroll and which palette/CHBase changes happen
   (or prepare the trace that Stage 1 will build).
2. Build a throwaway NES spike in `tests/feasibility/`, not shipped: 32x27 tiles, placeholder
   shapes, the 0.8x geometry, 8 sprites, and the observed row-scroll/palette events. Try the
   default GBDK NMI vs a custom NMI/timed loop (and, if needed, the pre-shifted-tile variant).
   Measure frame time, the line where each split lands, OAM/VRAM budgets and free cycles.
3. Produce 0.8x preview screenshots from the decoded title/play frames (and, if ready, the
   extracted art) for the user to judge text and pixel shape.
4. Deliver `docs/FEASIBILITY.md` with the numbers and a short recommendation.
5. **Gate G0:** go / adjust the runtime; default mapper or request an MMC3 sub-project.
   **Gate G1:** accept the 0.8x screen fit or choose an alternative. Stop here until answered.

### Stage 1 - Whole-game survey and Atari specification

Goal: complete code/data/behaviour inventory and the models/goldens needed for later stages.

1. Finish the static map: zero page, `$0400-$3BFF` regions, state variables, all routines,
   tables, screen banks, both character sets, PMG shapes, DLI chain and scroll helpers.
   Annotate the disassembly (`docs/atari_disasm*.txt`) and keep a symbols file.
2. Re-derive deterministic boot + START + SELECT/OPTION + fire/joystick input scripts (the
   copied `mcp_client.mjs` `startGame()` and `atari_trace.py` START sequence are River Raid /
   Keystone Kapers examples, not this game). Capture every reachable state: attract, high-score
   table, each option/player selection, play, target hits/explosions, bonus/rank messages,
   reload lockout, timer end and return.
3. Live traces: per-frame game variables, display-list values, per-row DLI/palette/HSCROL/CHBASE
   changes, PMG positions/shapes and collision latches. Save golden JSON and screenshots under
   `tests/data/` and `shots/recon/`.
4. Reverse each subsystem found in Stage 1: flow/rules, spawn and progression, object tables and
   movement, collision, scoring/bonus/rank/reload, timer/two-player, scroll/animation, RNG.
   Build Python models for anything procedural or timing-sensitive (scroll, RNG/spawn, collision
   if needed) and validate them against the traces.
5. Extract art/data into `assets/atari/extracted/`: screens, character sets, PMG shapes,
   colour tables, sound tables, message/rank strings. No redrawing of extracted art.
6. Complete the sound inventory from live **play** captures: each effect's POKEY register writes,
   channel/priority, distortion and volume behaviour, plus title-music data.
7. Deliver `docs/ATARI_RE_SPEC.md` with every claim marked *verified* or *hypothesis*, and all
   open questions. **Gate G2:** NES input mapping. **Gate G3:** RNG exactness policy.

### Stage 2 - Scaffolding, build and test harness

Goal: a reproducible NES build and a booting ROM before any full game work.

1. `src/platform.h`, `src/config.h` (geometry, scale, vertical offset, frame constants), shared
   module skeleton and NES-only directory. Shared files never include NES headers directly.
2. `build.ps1` with the chosen runtime/mapper from G0: `./gbdk/bin/lcc -mmos6502:nes`,
   `-Wl-j -Wl-m`, ROM-size check, map check, free-RAM print and overflow failure, banked-module
   checks. A `Makefile` may mirror it.
3. `tests/mcp_client.mjs` adapted with this game's deterministic start recipe; `nes_smoke.mjs`
   checks boot, CHR load, display list/nmi running, and the start sequence.
4. Asset pipeline tools: `tools/extract_atari_assets.py`, `tools/resample_08.py` (or equivalent)
   and `tools/gen_nes_art.py`; the first static title screen is converted and displayed.
5. Deliverable: NES ROM boots to the converted title screen and the smoke test passes.

### Stage 3 - Display engine

Goal: build the complete NES renderer against the Stage 1 display model.

1. Implement the static scene renderer for title/attract and play: converted mode-4 picture,
   mode-2 text/HUD, 0.8x remap, tile cache/CHR updates, vertical placement and border colour.
2. Implement the row-scroll/raster mechanism chosen at G0: per-band fine scroll and any palette
   updates; compile CHBASE changes into tiles; update only dirty NES tiles after cell changes.
3. Implement OAM for the recovered PMG set (four player glyphs, four missile lanes and the
   eight shot/explosion slots via the spare lane where confirmed), with scaled positions/shapes,
   shadow OAM, priority and any band multiplex; keep the sprite-per-line check in the test suite.
4. Map colours and attributes; run the G4 check for any palette, sprite or tile-budget
   compromise. Compare title and play frames against the Atari reference at the same state
   (palette-index comparison plus NES palette screenshot).
5. Tests: `tests/nes_display.mjs` (static title/play), raster/scroll stability and expected row
   positions, OAM positions, CHR/tile usage, boot and frame pacing. User playtest checklist for
   the visual result.
6. Deliverable: title screen and the full play display with moving playfield and sprites.

### Stage 4 - Playable core

Goal: the game is playable from START through firing, scoring, objects and timer expiry.

1. Port input and frame timing first: joystick axes, fire, START/SELECT/OPTION mapping from
   G2, two-controller read, 60 Hz tick, last-player index and console key handling.
2. Port the player/aim state: x position/limits, left/right movement, fire, ammo count, reload
   rule, fire effects. Validate with the Stage 1 trace, not with emulator impressions.
3. Port object spawning and active-object tables: RNG policy from G3, spawn conditions, movement,
   timers, screen/PMG character updates, object lifetime/destruction. Split into Python model
   (validated) then C/asm.
4. Port collisions using the actual masks/positions and the Atari latch timing; port scoring,
   ammo, bonus/rank decisions and the game timer (`$3087`, including its bonus reset).
5. Keep the frame loop honest: profile peaks in Mesen; move hot routines to NES 6502 assembly
   if needed; do not replace 60 Hz with a silent 30 Hz. Add `nes_gameplay.mjs` / host model
   tests and a user playtest checklist.
6. Deliverable: a playable round, even if title/high-score flow and sound are still basic.

### Stage 5 - Complete game flow

Goal: match the original's modes and rules, not only the play loop.

1. Finish SELECT/OPTION semantics, the last-player index and two-player behaviour; both
   score/ammo rows, timer expiry, the bonus continuation (`$3087=$30`, higher threshold) and
   the return to attract. No separate game-over screen is assumed until Stage 1 proves one.
2. Attract/title/high-score/rank screen and message rows (`BONUS`, next bonus time, rank names)
   exactly as recovered; all static and dynamic text.
3. Port every remaining object type/behaviour and difficulty/progression branch found in Stage 1;
   close all TBD items in the spec. Any new screen or rule requires a new trace and model.
4. Add `nes_flow.mjs` covering mode transitions and both player selections; user playtest.
5. Deliverable: full game flow with the original screen transitions.

### Stage 6 - Sound

Goal: audible fidelity where practical on the 2A03.

1. Capture every sound in real play with POKEY register values per frame (pitch, distortion,
   volume, channel, timing) and the exact trigger conditions. Do not use attract as the source.
2. Allocate 2A03 channels and priorities for the title tune and each effect; implement waveform/
   envelope and sequencing for the title tune; convert POKEY pitch/distortion to NES period/noise
   rates using the documented conversion, then tune by ear against captures.
3. Tests with Mesen APU state/Lua for which channels are audible, plus a user listening checklist.
   Known limits (four POKEY voices against the 2A03's two pulses, triangle and one noise
   channel) are stated at the G4/plan level rather than hidden.
4. Deliverable: title music and all in-play effects wired to the same events as the Atari game.

### Stage 7 - Polish, regression, and handover

Goal: a complete NES port with evidence.

1. Run the full test suite, compare representative frames/sounds/state timelines against Atari
   goldens, and profile worst-case play.
2. Check ROM/RAM/CHR budgets, fixed-bank overflow, mapper/runtime assumptions, and both
   controllers; update `BUGS&FEATS.md` through `[~]` to `[x]` on user-confirmed playtests.
3. Side-by-side visual/timing comparison report; final checklist and `HANDOFF.md` rewrite.
4. Deliverable: final NES ROM, test reports, and a playtest list. Only then start `GB_PORT_PLAN.md`.

## 5. Decision gates

| Gate | When | Question |
|---|---|---|
| **G0** | End of Stage 0 | Is the NES display/raster design feasible at 60 Hz on the default runtime/mapper? Choose timed kernel vs pre-shifted tiles; approve a custom NMI/`crt0` if needed. If the default mapper cannot do it, present the measured case and ask about an MMC3 sub-project. |
| **G1** | Stage 0/3 preview | Accept the 0.8x horizontal fit (256x216) and the resulting text/pixel changes, or choose an alternative screen treatment. |
| **G2** | End of Stage 1 | Approve/adjust D14: fire on A, OPTION on B, START/SELECT as themselves, left/right only, and how the two controllers/console keys address the two player indices. |
| **G3** | End of Stage 1 | POKEY `RANDOM`: exact sequence/phase policy or an equivalent software generator preserving the call-site odds. |
| **G4** | Stage 3, or whenever a measurement first shows it | Any palettes, attributes, sprite-per-line, multiplex or CHR/tile budget that does not fit: list the options and their visible effect before choosing a compromise. If a mapper change is the only way, it goes back to the user as a separate approval, not a silent choice. |

### Gate decisions taken by the user (2026-12-15)

- **G0 = option A:** default GBDK-2020 NES mapper and CHR-RAM; no per-frame
  raster kernel. Moving-row fine-X/coarse variants are pre-shifted into
  tiles/CHR and updated as dirty tiles; static palette/CHBASE bands are baked
  into the four BG palettes/attributes (palette fit remains a G4 check). MMC3 is
  not approved and the full-span timed kernel is not used. A custom NMI/crt0 remains optional.
- **G1:** the 0.8x horizontal fit (256x216, vertical 1:1) is accepted for
  gameplay art and sprites. **Fonts/text are exempt and must be ported 1:1 and
  fitted into the 256-pixel NES screen** by layout/reflow, not horizontally
  resampled. The Stage 0 previews are not a final typography reference.
- **Deferred scenario:** widening the gameplay area and leaving sprites 1:1 is
  a possible later option only after the user playtests this feature and
  explicitly calls for it. Do not implement it before then.

Stage 1 must add: 1:1 font extraction and text-fit design, complete tile/CHR
variant counts for option A across all states, and the static palette/attribute
fit check. Gates G2 (input) and G3 (POKEY RANDOM) remain open.

## 6. Verification strategy

- **Atari side:** deterministic AltirraBridge scripts (NTSC) produce golden JSON traces and
  screenshots for every state; per-frame state, per-row DLIs/palette/HSCROL, PMG/collision
  latches, and sound captures in real play. The display model is checked against decoded Atari
  frames, not eyeballed.
- **Models:** Python models in `tools/` for scroll/raster, RNG/spawn and anything procedural or
  timing-sensitive are validated against those traces before C/asm is written. C version is
  checked against the model with host tests (`tests/host_*.ps1`, `zig cc`); asm versions against
  the same model in a host 6502 emulator or Mesen.
- **NES side:** Node `.mjs` suites on MesenCE-MCP reading addresses from the `.noi`. Tests read
  actual PPU state/OAM/CHR and compare against golden data; profilers measure peaks. Tile/sprite
  art is compared with the converted reference, never only by state tests.
- **Playtests:** the user runs the game from a checklist of exact repro steps. `BUGS&FEATS.md`
  entries stay `[~]` until the user confirms. Regression suites are run when relevant or asked
  for, per `AGENTS.md`.

## 7. Risks and mitigations

1. **Raster timing / mapper (highest):** 13 DLIs and per-row horizontal scroll on a machine
   without a DLI. The whole Atari simulation runs inside the deferred VBI and can extend into the
   displayed frame; on the NES the NMI must stay short and most logic runs in the frame loop.
   Mitigation: Stage 0 spike, measured line timing, own NMI, pre-shifted-tile alternative, and
   G0 before any mapper change.
2. **Screen fit and text:** 320 physical -> 256 forces 0.8x and fractional row scroll (1.6 NES
   px per mode-4 logical step). Text loses one column in five. Mitigation: G1 preview with real
   art; configurable rounding/accumulator; fallback options documented.
3. **Palettes:** Atari bands change background and playfield colours, while NES backgrounds
   have 4 palettes with a shared backdrop and 16x16 attribute cells. Exact colours may need
   raster palette writes or a documented compromise. Mitigation: Stage 3 colour mapping report,
   G4.
4. **PMG -> OAM:** DLI writes player X mid-frame; 8 objects per line plus multiplexing could
   exceed NES limits. Software collision must match hardware latch results. Mitigation: trace the
   DLI/PMG schedule; use separate OAM entries on distinct Y bands; validate collisions against
   latches.
5. **CPU and RAM:** 2 KB NES RAM against a larger Atari screen/state; C logic may not hold 60 Hz.
   Mitigation: Stage 0/2 budgets, dirty-tile updates, ROM/table placement, asm for hot paths;
   gate before cutting features.
6. **CHR/tile budget:** source-cell conversion across cell boundaries can create more unique
   tiles than a per-character count suggests. Preliminary counts are low; measure all states.
7. **RNG:** POKEY `RANDOM` sequence depends on cycle timing; an equivalent generator changes
   spawn order. Decide at G3 and record it.
8. **Sound:** four POKEY channels do not map one-for-one to the 2A03; distortion/noise semantics
   differ. Live captures and by-ear tuning; no fake approximation presented as exact.
9. **Unknown scope:** object types, bonuses, two-player flow and message screens may still
   contain subsystems not named here. Stage 1 is a breadth survey with an explicit open-questions
   list; every new behaviour gets a trace/model before porting.

## 8. Workspace layout (target)

```text
sea-wolf2/
  PORTING_PLAN.md  HANDOFF.md  PROGRESS.md  BUGS&FEATS.md  AGENTS.md
  build.ps1
  docs/            FEASIBILITY.md, ATARI_RE_SPEC.md, atari_disasm_*.txt, display notes
  assets/atari/    extracted/ (screens, fonts, PMG shapes, tables, sound data)
                   runtime/    (Altirra captures, git-ignored)
  tools/           extract_atari_assets.py, resample_08.py, gen_nes_art.py,
                   display_model.py, *_model.py, *_validate.py, probe/trace scripts
  src/             platform.h, config.h, main.c, display.c, input.c, player.c,
                   objects.c, collision.c, rng.c, sound.c, data.c
  src/nes/         NES-only runtime/asm/data
  tests/           mcp_client.mjs, nes_*.mjs, host_*.ps1, feasibility/, data/
  roms/  build/  shots/     (git-ignored)
```

Phase 2 (later) adds `src/gb/`, `build_gbc.ps1` and `GB_PORT_PLAN.md`; shared code must not need
rewriting just for the GB. The recon artifacts already produced during planning are under
`assets/atari/extracted/`, `assets/atari/runtime/boot/` and `docs/atari_disasm*.txt`.

## 9. Immediate next steps after approval

1. Read this plan with the user; settle G1's recommendation direction and any open decisions
   that should be made before measuring.
2. Run Stage 0, deliver `docs/FEASIBILITY.md`, and stop at G0/G1 with the measurements.
3. Then Stage 1, with no game code beyond the throwaway feasibility spike until the display
   architecture and fit are agreed.
