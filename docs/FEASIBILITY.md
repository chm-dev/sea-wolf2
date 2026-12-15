# Stage 0 - Feasibility measurements (gates G0/G1)

Measured 2026-12-15. Atari: AltirraBridge (NTSC), original `xex/Seawolf II.xex`.
NES: GBDK-2020 v4.5.0 spike in MesenCE-MCP (NTSC), mapper 30, CHR-RAM.
Numbers are measured unless marked **estimate** or **not built**.

**Gate decisions (user, 2026-12-15):**
- **G0 = option A:** default mapper, no per-frame raster kernel; pre-shifted
  tiles/CHR for moving rows, static palette/CHBASE bands baked into
  palettes/attributes. MMC3 and the full-span timed kernel are not pursued.
- **G1 = 0.8x gameplay art/sprites accepted; fonts/text exempt:** fonts/text are
  ported **1:1** and fitted into the 256-pixel NES screen, not 0.8x-resampled.
  The existing preview images are not a final text-layout reference.
- **Deferred:** widening the gameplay area and leaving sprites 1:1 may be
  considered only after the user playtests this feature and explicitly calls
  for it; do not implement it in this run.

Reproduce (AtariBridgeServer on `tcp:127.0.0.1:6502`; MesenCE-MCP on port 9100):

```powershell
python -I tools/atari_profile_stage0.py --token <token-file> --scenario all --frames 300
python -I tools/atari_profile_stage0.py --token <token-file> --scenario play_sweep --frames 600
python -I tools/atari_raster_trace.py --token <token-file> --scenario play --frames 600
python -I tools/atari_raster_trace.py --token <token-file> --scenario title --frames 300
python -I tools/atari_raster_events.py --token <token-file>
python -I tools/atari_capture_stage0.py --token <token-file>   # title/play/bonus shots
python -I tools/make_08_preview.py                              # 0.8x previews
.\tests\feasibility\build.ps1                                   # base spike
.\tests\feasibility\scroll_only\build.ps1                       # lead scroll-only variant
$env:SPIKE_ROM='build/feasibility/scroll_only.nes'
$env:SPIKE_NOI='build/feasibility/scroll_only.noi'
node tests\verify_feasibility_spike.mjs 60 0                    # mode 0 no kernel
node tests\verify_feasibility_spike.mjs 60 1                    # mode 1 scroll-only
Remove-Item Env:\SPIKE_ROM, Env:\SPIKE_NOI
node tests\verify_feasibility_spike.mjs 60                      # base spike probe
```

Outputs: `tests/data/atari_profile_*.json`, `tests/data/atari_raster_play.json`,
`tests/data/atari_raster_title.json`, `tests/data/atari_raster_events.json`,
`tests/data/nes_spike_probe.json` (+ `_mode0.json` / `_mode1.json` for the
scroll-only variant); screenshots/previews in `shots/stage0/`.

## 1. Atari: representative frames

Altirra instruction profiler, NTSC, 29,868 cycles/frame (the machine runs the
whole frame whether or not the game is busy). "Work" removes the measured idle
spin loops: the play foreground poll `$078A/$078C` and the title/attract music
wait `$086E/$0870` (the latter waits for `$14` to advance two frames). All
scenarios have **13 DLI handler entries per frame** (in play `$14A7` runs four
times; in attract `$14C9` replaces one of those entries).

| Scenario | Frames | Poll/frame | Title wait/frame | Work/frame | Max targets+shots | Notes |
|---|---:|---:|---:|---:|---:|---|
| title/attract | 300 | 5,327 | 10,767 | **13,774** | 3 (title rows) | title animation rows 0-2 scroll |
| play_idle (no input) | 300 | 16,028 | 0 | **13,840** | 3 | |
| play_sweep (fire held, left/right every 90f) | 600 | 15,796 | 0 | **14,042** | 6 | 3 targets on 217 frames; max 3 shots |
| play_player1 (SELECT -> `$04C7=1`) | 300 | 15,350 | 0 | **14,518** | 6 | same inputs as sweep |
| bonus (`score=99`, timer forced to 1) | 300 | 14,842 | 0 | **15,026** | 3 | real "NEXT BONUS TIME AT" branch, threshold `$95`, timer `$30` |
| timer_expiry -> attract | 300 | 4,903 | 9,985 | **14,980** | 3 | forced timer=1 with no score; returned to `$04C6=1` |
| attract_return | 300 | 4,903 | 9,985 | 14,980 | 3 | duplicate attract capture |

The peak active Atari work in these runs is **~15,000 cycles/frame** (bonus
message), with ordinary play ~14,000-14,500. The `play_sweep` maximum object
count was 3 targets + 3 shots; no frame with four shot slots was observed in
600 frames. No timer/score/bonus flow was forced except where noted; the bonus
scenario pokes the active player's score to BCD 99 and the timer to 1 only to
enter that otherwise real code path.

## 2. Atari: what the display actually needs per frame

The 27 screen rows are: 3 blank, 16 mode-4, 2 mode-2, 4 mode-4, 2 mode-2.
The display list at `$051F` has 13 DLI flags, nominal active lines
24,32,40,48,72,88,104,120,136,152,168,184,200. Verified by live RAM and a
play screenshot: the OS VBI restores `COLBK` from `COLOR4` (`$02C8=$36`) and
`CHBASE` from `CHBAS` (`$02F4=$38`) at the start of each frame; the DLI chain
then changes:

| DLI (line) | Handler | Visible effect (play values) |
|---:|---|---|
| 1 (24) | `$13F0` | `COLBK=$38` |
| 2 (32) | `$140C` | `COLBK=$3A` |
| 3 (40) | `$1428` | `COLPM0-3=$2A`, `COLBK=$3C` |
| 4 (48) | `$1453` | `COLPF1=$04`, `HPOSP0-3=$302F-$3032`, `COLPF0=$24`, `COLPF2=$2A`, `COLBK=$94`, `HSCROL=$3008[0]` |
| 5 (72) | `$14A7` | `HSCROL=$3008[1]` |
| 6 (88) | `$153F` | `HSCROL=$3008[2]`, `COLBK=$96` |
| 7 (104) | `$14A7` | `HSCROL=$3008[3]` |
| 8 (120) | `$14A7` | `HSCROL=$3008[4]` |
| 9 (136) | `$1573` | `HSCROL=$3008[5]`, `COLBK=COLPF2=$98` |
| 10 (152) | `$14EB` | `CHBASE=$20`, `HSCROL=$3009[6]=$300F` (player 0 counter `$3008[7]`) |
| 11 (168) | `$1505` | `CHBASE=$38`, `COLPF2=$2A`, `COLPF1=$04` |
| 12 (184) | `$14A7` | `HSCROL=$3008[8]` (player 1) |
| 13 (200) | `$1522` | `CHBASE=$20`, `COLPF2=$98`, `COLPF1=$00` |

Visible `COLBK` transitions in the play screenshot (post-WSYNC) are at active
lines 26, 34, 42, 53, 90 and 138. Palette and table bytes (`$1F6A-$1F75`,
`$15B2-$15B7`, masks `$4E/$4F`) were **constant on all 600 play frames and all
300 title frames** — the palette/CHBASE changes are static within these runs,
not per frame. OPTION-level changes (ENSIGN/ADMIRAL) were not traced in Stage 0;
Stage 1 must verify whether they change these tables. Only the HSCROL row-pair
offsets move every frame:

| Screen rows | Object | HSCROL slot | LMS changes in 600 play frames | Live trace |
|---|---|---:|---:|---|
| 7-8 | target 0 / title row | 0 | 51 | `atari_raster_play.json` |
| 9-10 | target 1 / title row | 1 | 48 | |
| 11-12 | target 2 / title row | 2 | 32 | |
| 13-14 | background wave 0 | 3 | 38 | |
| 15-16 | background wave 1 | 4 | 38 | |
| 17-18 | background wave 2 | 5 | 38 | |
| 21-22 | player 0 | 7 | 140 | |
| 23-24 | player 1 | 8 | 0 | inactive in this run |

HSCROL counters take all four values 0-3; the per-pair counter changes on
most frames while an object is active, and the display-list LMS pointer moves
by one byte when the counter wraps (coarse 4-logical-pixel steps, fine 1-logical
pixel = 2 physical pixels). At 0.8x this becomes 1.6 NES px per step: floor
mapping gives fine X 0,1,3,4 for counters 0-3. In title mode rows 0-2 scroll
and rows 3-6 do not; background waves/player rows are static.

The Atari display therefore does **not** require per-frame palette raster
changes. It requires per-row fine-X changes at 8 row-pair boundaries (lines
56, 80, 96, 112, 128, 144, 160, 192 in the spike's coordinate system), plus
static palette/CHBASE/tile remapping per mode. Coarse row-pointer movement
and cell content updates are handled by the tile/screen layer.

## 3. Atari 0.8x previews (G1)

The captured frame is 336x224; the active 320x216 screen is `x=8..327` and
`y=-8..207` (the first 8 active lines are the tail of the top blank border and
are filled with the sampled top-border colour). The previews use the proposed
nearest mapping `x_atari = floor((x_nes + 0.5) * 5 / 4)`, vertical 1:1, and do
not alter colours.

- `shots/stage0/preview_title_compare.png` and `preview_play_compare.png`
  (Atari 320x216 beside 256x216), plus `preview_*_08x_256x216.png`,
  `preview_*_nes_256x240.png` (placed at NES y=8..223).
- `shots/stage0/atari_title.png` is the boot/attract screen; `atari_play.png`
  is a dense play frame (found at frame 80 of the scripted run, 3 targets +
  3 shots); `atari_bonus.png` shows the real bonus message.
- The title and play previews are from captured raster frames, not extracted
  tile art; Stage 1/3 must replace the preview pipeline with the decoded
  screen/CHR conversion. The 0.8x fit loses one text column in five and turns
  the 2-physical-pixel row step into a fractional 1.6-pixel step; those are the
  visible items for G1.

## 4. NES feasibility spike (local unsloth Qwen4 builder + lead verification)

Two ROMs were measured. Both use the GBDK default runtime/NMI, 32x27
background at y=8..223, four BG/sprite palettes, 8 OAM sprites (sprite 0 plus
7 C-updated movers), mapper 30 and CHR-RAM.

- **Base spike** (`tests/feasibility/`, built by the local Qwen4 builder):
  `build/feasibility/seawolf_spike.nes`, a per-line timed kernel over lines
  31..213 that writes palette and fine-X/scroll. `_CODE $C000-$CB67`, kernel
  `$F000-$F0BF`, tables `$F100/$F200`. Data/BSS end at `$03A2` (~1.1 KiB free
  of 2 KiB internal RAM before stack/zero page); 8 BG + 4 sprite tiles (192 B
  of 8 KiB CHR-RAM); ROM 32,784 B (32 KiB PRG + header).
- **Optimized scroll-only spike** (`tests/feasibility/scroll_only/`, lead
  variant built from the same C screen): `build/feasibility/scroll_only.nes`.
  Sprite 0 is placed at line 79; an X-only fine-scroll kernel runs 38 groups of
  3 lines (lines 79..192) and writes `$2005` in hblank (measured dots
  272-294), with coarse X always 0. `_spike_mode` = 1 runs the kernel; mode 0
  skips it (same sprites/loop; `mark_a`/`mark_b` still execute).

MesenCE-MCP, paused frame stepping, 60 profiled frames
(`tests/data/nes_spike_probe.json`, `_mode0.json`, `_mode1.json`):

| Metric | Base per-line kernel | Scroll-only mode 1 | No-kernel mode 0 |
|---|---:|---:|---:|
| NMI entry -> after `vsync()` | 1,073-1,077 | 1,073-1,077 | 1,073-1,077 |
| Sprite-0 hit | line 31, dots 24-44 | line 79, dots 24-44 | none |
| Window A after `vsync()` -> hit (includes C 7-sprite update) | 4,832-4,842 | 10,287-10,298 | n/a |
| C 7-sprite update (`mark_a` -> kernel entry) | **3,354-3,657** | 3,362-3,665 | 3,363-3,666 |
| Kernel band (hit -> `_k_done`) | **20,869** (lines 31..214) | **13,027** (lines 79..193) | 0 |
| Window B (mark_b -> next NMI) | 2,984-2,990 | 5,369-5,378 | 25,040-25,346 |
| Frame (NMI -> NMI) | 29,778-29,783 | 29,778-29,783 | 29,779-29,783 |
| Free for game logic before NES-only work | ~4,100-4,500 | **~11,990-12,320** | **25,040-25,346** |
| `$2007` palette write dots | 221-243 (visible; ignored) | none | none |
| `$2005` write dots | 191-303 | 272-294 (hblank) | none |

The scroll-only screenshot was checked against the expected tile patterns: rows
88-95 have fine X 1, rows 96-103 fine X 3, rows 152-159 fine X 3, rows
160-183 fine X 0, matching the event table (zero pixel mismatch in the fitted
tile-pattern test). The base kernel's palette writes and out-of-hblank scroll
writes corrupted its visual output; its CPU numbers remain valid.

Findings:

1. **The full-span per-line kernel does not leave enough CPU.** Its 20,869
   cycles plus the 1,073-cycle GBDK NMI and a C sprite update (~3.4-3.7k)
   leave only ~4.1-4.5k free cycles/frame. The Atari's measured active game
   work is ~14,000-15,000 cycles/frame, before any NES-only collision/OAM/VRAM
   work. The kernel busy-waits through the whole span because mapper 30 has no
   scanline IRQ.
2. **An optimized scroll-only kernel is still tight on the default mapper.**
   With palette/CHBASE baked static (section 2), the per-frame raster work
   reduces to the fine-X row events; the measured scroll-only kernel (first
   event line 80, last line 192) leaves **~12.0-12.3k free cycles/frame** with
   the C 7-sprite update still inside the frame. Replacing that C update with
   hand-written 6502 OAM code (D8) would raise the budget to roughly
   14.5-15.5k cycles/frame (**estimate**; asm OAM cost not measured in this
   spike), but that is about the Atari peak before any NES-only
   collision/tile/sound work. Splitting game logic into the event gaps was
   not demonstrated and remains risky.
3. **C OAM updates are much too slow** (3,354-3,665 cycles for 7 sprites);
   moving objects and shots will need hand-written 6502 OAM building (D8).
4. **Palette event correctness in the base spike:** $2007 palette writes at
   dots 221-243 (visible rendering) did not change the screenshot backdrop.
   The live Atari trace shows palettes/CHBASE are static per mode/level, so
   the design should bake them into tiles/attributes instead of writing them
   every frame. The base spike's fine-X table is correct; its scroll writes
   were not all in hblank. The scroll-only variant fixes the scroll timing.
5. **No-kernel mode 0 is the roomy path:** 25,040-25,346 free cycles/frame
   after the GBDK NMI and the same C sprite update. This is the budget for
   carried-over game logic (~14-15k) plus NES-only tile/CHR/OAM/VRAM work if
   the moving rows are handled by pre-shifted tiles/CHR instead of a timed
   kernel.
6. A custom NMI/`crt0` (road-race sibling measurement) saves roughly 200 cycles
   versus GBDK's NMI; it cannot by itself close the kernel gap. It is not
   needed for the no-raster path and was not built here.

## 5. Gate G0 options

The default-mapper **full-span per-line timed raster kernel** is ruled out by
measurement at 60 Hz: ~4.1-4.5k free cycles/frame against ~14-15k of Atari
work. The optimized scroll-only kernel is much better but still only
~12.0-12.3k with C OAM code (~14.5-15.5k after asm OAM), leaving little or no
margin for the NES-only work. The options to put to the user:

- **A - default mapper, no per-frame raster kernel (pre-shifted tiles/CHR
  rows):** bake each moving row's fine-X and coarse-row variants into tiles
  and update only dirty tiles/CHR in vblank; bake the static palette/CHBASE
  bands via the four BG palettes/attributes, or accept a clearly documented
  colour compromise at G4. Free CPU is the measured no-kernel budget
  (~25.0-25.3k) less actual NES tile/OAM work. Requires Stage 1/3
  tile-variant counts across all states and the palette fit check; no mapper
  approval.
- **B - MMC3 scanline IRQ (separate sub-project, needs user approval):** keep
  continuous game logic and service the scroll events (and any palette
  transitions that cannot be baked) from short IRQs; mapper change is a larger
  sub-project and is not pre-approved (D6).
- **C - default mapper, optimized scroll-only timed kernel + asm OAM:** the
  measured scroll-only variant shows ~12.0-12.3k free with C OAM, roughly
  ~14.5-15.5k after asm OAM. This is marginal against the Atari peak and leaves
  no room for collision/tile/sound work; not recommended without Stage 4
  measurements, and splitting logic between events was not demonstrated.
- **D - accept a reduced raster approach (30 Hz or dropped scroll events):**
  changes fidelity; not recommended under D7/D2.

Recommendation for G0: do **not** choose the full-span kernel. Investigate A
first (it preserves the default mapper and 60 Hz and has the measured largest
CPU margin); if the Stage 1/3 tile or palette analysis shows A cannot fit,
present the measured case for B at the user's decision. A custom NMI/`crt0`
is optional (saves ~200 cycles) and not a gate blocker.

**G0 decision (user, 2026-12-15): option A.** Default mapper, no per-frame
raster kernel. MMC3 is not approved and the full-span timed kernel is dropped.
The no-kernel budget (~25k free before NES-only work) is the working budget;
Stage 1/3 still have to quantify tile/CHR variants and the palette/attribute
fit before implementation.

## 6. Gate G1

The 0.8x previews are in `shots/stage0/preview_*_compare.png`. The user should
judge the text loss (one column in five) and the fractional row scroll step.
No alternative fit was implemented or measured in Stage 0.

**G1 decision (user, 2026-12-15):** the 0.8x fit is accepted for **gameplay art
and sprites**, but **fonts/text cannot be scaled this way**. Fonts/text must be
ported **1:1 and fitted into the 256-pixel-wide screen** (layout/reflow), not
horizontally resampled. The previews with scaled text are superseded for text
areas and should not be used as the final typography reference. The future
scenario "widen the gameplay area and leave sprites 1:1" is explicitly deferred
until after the user playtests this feature and calls for it; do not implement
it now.

## 7. Open items / not measured

- Option A must be implemented and measured: build a pre-shifted-tile/CHR
  version of the moving rows and measure its tile/CHR and OAM costs across
  title/play, both players and OPTION levels (no-kernel mode 0 only measured
  the CPU budget, not the tile workload).
- Fonts/text 1:1 extraction and fit into 256 pixels is Stage 1/2 work; the 0.8x
  previews are not the final text layout.
- Palette fit: 13 static DLI colour bands against four BG palettes/attributes
  is a Stage 1/3 G4 check; no compromise was chosen in Stage 0.
- Widening the gameplay area with 1:1 sprites is deferred until after a user
  playtest and an explicit user call.
- Custom NMI/`crt0`: not built; sibling measurement ~200-cycle saving only.
- Sound, input mapping and gameplay RE remain Stages 1-6; no game logic was
  ported in Stage 0.
