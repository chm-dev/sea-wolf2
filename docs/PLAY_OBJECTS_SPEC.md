# Seawolf II — play-object layer specification (ATARI → NES)

Analysis-only RE result for the NES play screen. Evidence: the six Stage-1 golden traces
(`tests/data/atari_trace_*.json`), the runtime memory image
(`assets/atari/extracted/mem_0400_3BFF.bin`), the extracted charsets, the disassembly
(`docs/atari_disasm_0400.txt`), the live raster captures (`tests/data/atari_raster_*.json`)
and the real Altirra screenshots (`shots/recon/*.png`). Tool that produces every number and
asset here: `tools/play_objects_analysis.py`; outputs in
`assets/atari/extracted/play_objects/` (art JSON+PNG, position tables, motion tables,
invariants, verification report, reconstructed frames + diff images).

**Headline correction.** The four PMG players with shapes `$0945/$094D/$0955/$095D` and
HPOS `$303B-$303E` are **not** boats/mines: they are the **four clouds in the sky**. The
top-water ships are the **target slots** drawn as multi-glyph playfield art in display-list
rows 7-12. The lower-water black "mines" are **playfield glyph art in the three scrolling
wave row pairs** (DL rows 13-18) — there is no per-mine state in RAM. Nothing in the play
screen is drawn from the "surface boat" model the port currently uses.

Claims are tagged ***verified*** (reproduced by the reconstruction at pixel level, or read
directly from the live trace for every frame) or ***hypothesis***.

---

## 0. Coordinates, frames, trace reading

- ***verified*** The 336×224 Altirra screenshot contains the complete 320×216 play frame at
  **x 8..327, y 0..215** (not y 4..219; the lead's "active y = raw − 4" was an artefact).
  `raw_x = atari_x + 8`, `raw_y = atari_y`. The 320×216 frame is the coordinate system used
  in this document ("frame coordinates").
- ***verified*** Visible row v (0..25) shows display-list row v+1; visible row 26 (y 208..215)
  shows DL row 0 (blank). 27 rows × 8 lines. Rows: DL 0-2 blank, 3-6 mode-4 picture
  (sky/hills/clouds), 7-12 HSCROL target rows, 13-18 HSCROL wave rows, 19-20 mode-2 text
  (type-7 banner re-points them to mode 4), 21-24 HSCROL player rows, 25-26 mode-2 HUD.
- ***verified*** Trace regions: `blk`=$3000-$30B2, `disp`=$0500-$05FF (live DL copy at
  $051F), `scr`=$2500-$2FFF, `colt`=$1F6A-$1F75, `dli`=$15AC-$15B7, `zp`=$004E-$00CD,
  `pmgmem`=$3300-$37FF. Labels in the trace JSON match these addresses (do not swap
  `colt`/`dli`).
- ***verified*** `$14` (OS frame counter) is not captured; its phase is anchored from the
  boat-drift frame `d` (first frame where `$303B` goes 40→41): `$14(n) = (n − d) & 255`.
  `d` is 198 for play_idle/play_fire/play_move/p2_fire/round_idle_expiry/bonus, 197 for
  start_during_play in the goldens. The only use inside the object layer is the DLI
  jitter (below) and the presentation cadence gate.
- ***verified*** DLI colour chain (per-line raw y; `colt[n]`=$1F6A+n, `dli[n]`=$15AC+n):
  - y=18 `colt[9]`→BK; y=26 `colt[10]`→BK; y=34 `colt[11]`→BK; y=32/33
    `colt[0..3]`→COLPM0-3; y=40 `colt[5]`→PF1; y=41 HPOS0/1 ← $302F/$3030; y=42 HPOS2/3 ←
    $3031/$3032; y=44 `colt[4]`→PF0; y=45 `colt[6]`→PF2 and `dli[6]`→BK;
  - y = 82+X `dli[7]`→BK, y = 130+X `dli[8]`→BK and PF2, with
    **X = (($14>>4)&3), 3→1** (the `$1594` delay loop; 0..2 lines). BK water bands:
    0x94 from 45, 0x96 from 82+X, 0x98 from 130+X.
  - y=144 CHBASE←$20; y=160 CHBASE←$38, PF2←`colt[6]`, PF1←`dli[10]`; y=191 CHBASE←$20,
    PF2←`dli[9]`, PF1←`dli[11]`.
  - Top-of-frame registers (OS VBI shadows $02C0-$02C8, verified from the image $1F61):
    COLPM0-3 = 0C 0C 0E 0E, PF0=2E, PF1=0C, PF2=C4, PF3=00, BK=36; PRIOR ($026F)=$11,
    GRACTL=$03, DMACTL=$3E, PMBASE=$30, CHBASE=$38.
- ***verified*** Mode 4 rows use ONE 44-byte code line (glyph line = scanline within the
  row); HSCROL rows (DL opcode bit 4) show window start `8*LMS + 32 − 2*counter`, else
  shift 0. Counters per visible row pair: rows 6/7 → $3008[0], 8/9 → [1], 10/11 → [2],
  12/13 → [3], 14/15 → [4], 16/17 → [5], 20/21 → $300F, 22/23 → $3010.
- ***verified*** PMG: single-line resolution; a player data byte at page offset p (pages
  $3400/$3500/$3600/$3700 for P0..P3, $3300 for the four missiles) is displayed at frame
  y = p − 16. Player: 8 bits × 2 px = 16 px wide, left edge x = (HPOS − 48)*2. Missile:
  2 bits = 4 px, bits (1,0)=M0 ... (7,6)=M3, bit1/bit7 = left px pair. Prior $11 bit 4
  puts all PMG behind the playfield: a PMG pixel is visible only where the playfield
  pattern is 0 (BK). **PMG objects never overwrite target/mine/sub art.**

---

## 1. Object inventory

| Layer | What | Storage | Drawn by | Frame y | Frame x | Colours |
|---|---|---|---|---|---|---|
| Sky | 4 clouds | PMG players 0-3, shapes $341C… | PMG | 12..19 (P0/P1), 16..23 (P2/P3) | (HPOS−48)*2, HPOS=$303B-$303E | P0/P1 0x0C, P2/P3 0x0E |
| Top water | 3 target ships (types 1-7) + explosions 8/9/$A | playfield DL rows 7-12, 8 codes × 2 rows per slot | BG glyphs | 48..63 / 64..79 / 80..95 | 320 + 2c − 8k (art box) | BK water, PF0 $24 brown, PF1 $04 grey, PF2 $2A gold (inverse cells: PF3 $00 black) |
| Lower water | black mines (3 per row pair, repeating) | playfield DL rows 13-18 strip cells | BG glyphs | 96..111 / 112..127 / 128..143 | 8*(cell−LMS) − (32−2c) | black ($00 via inverse codes), PF0/PF1 unused by the art |
| Banner | type-7 block-letter banner | playfield DL rows 19-20 (re-pointed mode 4) | BG glyphs (CHBASE $20) | 144..159 | 8*char − (32−2c) | BK, PF0/PF1/PF2 (gold/grey/brown) |
| Players | 2 subs (64×16 each) | playfield DL rows 21-24 | BG glyphs | 160..175 (P0), 176..191 (P1) | 2*X − 128 | left: inverse art (black/grey/brown); right: gold/grey/brown |
| Shots | P0 shots 0-3 (missiles), P1 shots 4-7 (players) | PMG page $3300 / pages $34-$37 at offset = shadow life | PMG | y = offset − 16 | (X−48)*2 | observed: P0 shot **black $00**, P1 shot **gold $2A** (open question §10) |
| Water hits | playfield-explosion burst | wave strip cells overwritten with codes 4F/50, 51/52 | BG glyphs | wave rows | hit X | black |
| HUD | score/time/munition | mode-2 rows 25-26 ($0580/$05A8) | BG glyphs | 192..207 | 8*char | lit = (0,14,77) navy (open question §10), unlit = BK $98 |

No other objects exist in play. The ship/mine/sub art is **not** baked into the port's
background in the Atari: it is live, scrolling playfield content.

---

## 2. Top-water ships (target slots 0..2)

### 2.1 State → screen mapping (***verified***)

Per slot s=0..2, state bytes `$3045+s` occ, `$3048+s` type, `$304B+s` aux, `$304E+s` e4e,
`$3051+s` dir, `$3054+s` ctr, `$3057+s` timer. The **type byte is an art-table index**:
`$139E(type)` copies a 16-byte code blob into the slot's two screen-RAM cells, 8 codes for
the top row (DL row 7+2s) and 8 for the bottom row (DL row 8+2s):

| type | art pointer | top-row codes (8 cols) | bottom-row codes (8 cols) | pad cols | note |
|---|---|---|---|---|---|
| 1, 2 | $2556 | 00 07 08 09 0A 0B 0C 0D | 00 11 12 12 12 12 12 13 | 1 (left) | steamer/cargo, 7 glyph cols = 56 px wide |
| 3, 4 | $2566 | 00 01 02 03 04 05 06 00 | 00 0E 0F 0F 0F 0F 10 00 | 1 | masted steamer, 6 art cols + hull ends (art 56 px) |
| 5 | $2576 | 00 00 14 15 16 17 00 00 | 00 00 1C 1D 1D 1E 00 00 | 2 | small launch, 4 art cols = 32 px |
| 6 | $2586 | 00 00 18 19 1A 1B 00 00 | 00 00 1F 1D 1D 20 00 00 | 2 | small launch (variant) |
| 7 | $2596 (art A) | 00 00 A1 A2 A3 A4 A5 00 | 00 00 A9 AA AA AA AB 00 | 2 | **super-sub** (inverse codes → black/brown/grey); 3 art frames, see §2.4 |
| 8 | $25C6 | 00 00 53 54 55 56 57 00 | 00 00 58 59 5A 5B 5C 00 | 2 | hit/explosion state 1 (gold burst) |
| 9 | $25E6 | 00 00 00 C2 C3 00 00 00 | 00 00 00 DD DE 00 00 00 | 3 | explosion state 2 |
| $A | $25D6 | 00 00 C9 CA CB CC 00 00 | 00 00 00 CD CE 00 00 00 | 2 | explosion state 3 |

- ***verified*** Destination cells (screen RAM): top row = `$275E + $60*s`, bottom row =
  `$278E + $60*s`. `$275E`,`$27BE`,`$281E` (top); `$278E`,`$27EE`,`$284E` (bottom).
  A spawn starts with the cells still holding the previous occupant's art; `$139E` runs in
  the same VBI before the art appears. Despawn leaves the cells as they are.
- ***verified*** Charset: all ship glyphs are 8×8 in the mode-4 charset at **$3800**
  (`assets/atari/extracted/charset_mode4.bin`); glyph = code & $7F; bit 7 = inverse.
  Pixel mapping: glyph byte → four 2-bit indices, MSB first, each drawn 2 px wide.
  Normal code: 0=BK, 1=PF0 ($24 brown), 2=PF1 ($04 grey), 3=PF2 ($2A gold).
  Inverse code: 0=BK, 1=PF0, 2=PF1, 3=PF3 ($00 black). Extracted PNGs:
  `assets/atari/extracted/play_objects/target_type_<n>.png` (64×16 RGBA, transparent pad).
- ***verified*** Vertical extent: the top row uses glyph scanlines 0..7 at frame y =
  48+16s .. 55+16s; the bottom row at 56+16s .. 63+16s. Most types only draw the top
  12-13 lines (their bottom-row glyphs are empty in lines 4..7).
- ***verified*** A target's visible bounding box per type is the art box cropped to the
  non-pad glyph columns; top-row pad is on the left, bottom-row art may start one column
  later (e.g. type 7: top A1..A5 at cols 2..6, bottom A9/AA/AC.. at cols 2..6).

### 2.2 Position formula (***verified***)

Let k = (top-row LMS) − template, template values from the runtime DL template $2512:
slot0 top $2732, bottom $2762; slot1 $2792 / $27C2; slot2 $27F2 / $2822. Both rows move
together (same k). c = `$3008+s` (0..3). The code cells sit at fetch char 44
(template + $2C), so the art-box left edge in frame coordinates is

**x_box = 320 + 2*c − 8*k**   (k is a signed byte offset; k 0..48 for dir −1/start, 48→0 for dir +1).

The visible art starts at x_box + 8*pad_cols. Check (play_idle f412, slot0 type 3,
k=$10, c=2): x_box = 320+4−128 = 196; +8 pad = 204, width 56 → 204..259 (observed 204..251
non-BG due to hull edges). y = 48+16s.

The same k/c rule is what the DLI/HSCROL hardware renders; the tool's renderer does not
use this closed form, it renders LMS/HSCROL directly, and the two agree.

### 2.3 Movement (***verified***)

- Row scroll helper `$1277` (dir = target dir byte): dir `$FF` → counter −1, wrap 0→3 and
  LMS +1 byte; dir `$01` → counter +1, wrap 3→0 and LMS −1 byte. Net **content moves
  2 px per step in the dir direction** (x_box −2 for `$FF`, +2 for `$01`).
- Movement loop runs every VBI for occupied slots 2→0: if aux==0 → aux←e4e, one scroll step
  (above), ctr++ ; else aux−−. e4e = TYPE_DELAY[type] = `$15DD` = `00 01 01 01 01 00 00 01`:
  types 1,2,3,4,7 step every **2nd frame** (1 px/frame average); types 5,6 step **every
  frame** (2 px/frame). ctr ≥ $C0 (192) → natural despawn (clears occ/type/dir/ctr; art
  cells keep their last content, aux/e4e/timer unchanged).
- Lifetime: 192 steps → 384 frames for e4e=1, 192 frames for e4e=0. Total travel 384 px =
  64 px art + 320 screen: the ship enters completely from one edge and leaves at the other.
- Spawn (`$0C5F`): type, e4e, aux=0, ctr=0, dir=TYPE_DIR[type] (`$15E7` = 00 FF 01 FF 01
  FF 01 01), then `$0C91`: LMS both rows := template + (dir negative ? 0 : $30), counter
  `$3008+s` := 0. `$30` = 48 bytes = 384 px. So dir +1 spawns with x_box = −64 (art box
  just left of the screen, entering from the left), dir −1 with x_box = 320 (entering
  from the right). ✓ observed play_idle slot2 (dir +1) x_box 320→318→…→−? left to right.
- On the coarse-step wrap the game also keeps the wave rows in range (§3.3).
- Direction is fixed for the target's life (no reversal).

### 2.4 Type 7 (super-sub) (***verified*** structure, ***hypothesis*** on timing details)

- Only slot 1 (type state bytes at `$3049` type / `$3055` ctr). Spawn forces A=7
  (`$0C5D`), same tables; **art frames by ctr**: ctr < $40 → art A ($2596, codes A1..A5 /
  A9 AA AA AA AB); $40 ≤ ctr < $80 → art B ($25A6: 00 00 A6 A7 A8 00 00 00 / 00 AC 92 92
  92 AD 00 00); ctr ≥ $80 → art C ($25B6: 00 00 00 AE AF 00 00 00 / 00 B0 B1 B2 B3 B4 00
  00). Foreground routine `$0F70-$0FA6` writes the cells when ctr equals $40 / $80; the
  first frame uses art A from the spawn call. (The alternate art bytes are copied from
  $25A6/$25AE and $25B6/$25BE to $27BE/$27EE = slot 1 cells.)
- The row-buffer art lags a type change by one frame for the explosion states 9/$A
  (refresh happens when timer==8): observed at play_fire f233/f241, p2_fire (6 frames).
- During a special target's life the foreground plays the ch4 tone (not our scope) and
  writes `$30A5 := $20` for slot-1 type 7 in play mode; the VBI decrements it and at 0
  restores DL rows 19-20 to `42 96 26 82` (mode-2, LMS $2696). Banner see §5.
- No separate "type-7 hit" logic is modelled differently; the hit path is the same.

### 2.5 Hits and explosions (***verified***)

- Collision scan (bucket table $1F5A = 40 50 60 70 80 90) uses the shot life+4: bucket Y<3
  (v < $60 → shot life < $5C → shot in the upper water) hits the target slot Y. Consumed
  shot slot X: `$3057+Y := 8`, dir := 0, type := 8; the same-VBI timer decrement leaves 7.
- Explosion loop (slots 0..2, type ≥ 8): if timer==8 refresh art via `$139E(type)`;
  timer−−; at 0: type++ and timer := 8; when type reaches $B → despawn via `$136D`
  (restores DL rows from template, counter 0). Visible states: type 8 on the hit frame,
  9 at +7, $A at +15, despawn +23. Art sequence: 8 ($25C6 burst), 9 ($25E6), $A ($25D6).
  Explosion art is swapped in the same two cells (same position formula, no motion change:
  the row keeps scrolling only through the movement loop while the slot is occupied).

---

## 3. Lower-water black mines (wave rows)

### 3.1 What they are (***verified***)

Not PMG, no RAM state per mine. Three repeating black mine composites live in the
screen-RAM strips of the three HSCROL wave row pairs (DL rows 13-14, 15-16, 17-18):

| pair | HSCROL counter | top row (DL) | bottom row (DL) | y range | b5,b6 strip cells (8 copies, 10 bytes apart) | b7 strip cells |
|---|---|---|---|---|---|---|
| 0 | $300B | 13 | 14 | 96..111 | $28A9 +10n | $294A +10n |
| 1 | $300C | 15 | 16 | 112..127 | $29E9 +10n | $2A8A +10n |
| 2 | $300D | 17 | 18 | 128..143 | $2B29 +10n | $2BCA +10n |

- Art: top row codes `$B5 $B6` (inverse of glyphs $35/$36), bottom row `$B7` at one
  character to the right (inverse of $37). Glyph bytes (charset $3800):
  $35 = `0f 3f 3f 3f 0f 03 0c 03`, $36 = `c0 f0 f0 f0 c0 00 00 00`,
  $37 = `c0 30 30 c0 00 00 00 00`. Inverse codes → pattern 3 uses PF3 = **$00 black**
  (pattern 1/2 would be PF0/PF1 but the art uses only the '11' pattern): blob rows 0..4
  (16×5 px), trail rows 5..7 in $B5 and rows 0..3 of $B7 in the next row.
  Composite **16×12 px** (blob 16×5 at the top of the top row, dotted trail 2 px wide).
  Extracted: `assets/atari/extracted/play_objects/mine_16x12.png`.
- Counts: 8 copies per strip; because the strip is 80 bytes and the row scrolls, at any
  time 3-4 mines per row pair are on screen at x spacing 80 px (plus one entering/leaving).
- The 80-px spacing and the 10-byte period are the reason no periodic re-seeding is
  needed until 40 bytes of LMS drift; see 3.3.

### 3.2 Position formula (***verified***)

With k = LMS − template (templates: rows 13..18 = $287A,$291A,$2A32,$2AD2,$2AFA,$2B9A;
pair 1 has the strip at negative offsets: cells at template−73+10n, i.e. it scrolls in
from the left), c = the pair counter, and the top-row cells C = strip cells:

**x(b5 of mine n) = 8*(C_n − LMS_top) − (32 − 2*c)**; the b6 glyph is the next 8 px;
the bottom-row b7 sits at x + 8. Visible mines: −16 ≤ x < 320. y = 96+16*pair for the
top row (8 lines), 104+16*pair for the bottom row (4 lines used).

### 3.3 Movement (***verified***)

- Presentation block `$0B36` runs only in play (`$04C6==0`) and only when
  `($14 & mask)==0` with mask 3 (ADMIRAL, $04CE==0) or 7 (ENSIGN): every **4th** (or 8th)
  frame. It calls `$1277` on counters 3,4,5 with dirs **−1, +1, −1** → pair 0 and 2 scroll
  left, pair 1 scrolls right, **2 px per step** → 0.5 px/frame (ADMIRAL), 0.25 px/frame
  (ENSIGN), same phase for all pairs.
- LMS wrap: `$307B` counts down; when it wraps ($FF→$4F) the block subtracts $28 from the
  LMS of rows 13,14,17,18 and adds $28 to rows 15,16 ($0B9D-$0BFD). So the wave LMS stays
  within 0..40 (pair 0/2: k 0..40; pair 1: k 0..−40) — with the 10-byte strip period this
  is visually seamless and the mine motion is continuous (k cycles, never runs out of
  strip). Verified in the traces: mine x steps are 0 or −2 (pairs 0/2) / +2 (pair 1),
  every 4th frame (91 steps in 362 play frames of play_idle: 0.5 px/frame). The user's
  "mines change between frames" is this scroll plus the target-like step phase.
- Mines have no hit points, no state, and are not removed when hit. A shot whose
  life+4 bucket is ≥ 3 (shot life ≥ $5C, lower water) and whose collision latch bit
  `$3095[slot]&$08` is set writes a **playfield explosion record**: cells at the hit X in
  the wave rows get burst glyph codes ($4F/$50 on the top row, $51/$52 on the bottom row —
  seen in play_fire f607+ at the pair-4 strip cell 5 and p2_fire f435 at pairs 3/5), the
  record is drawn for 8 frames (`$3072+slot` = $10 decremented twice per frame) and the
  cells are cleared (observed zero cells afterwards). This is the only way mines are
  modified at runtime.
- The strip cells are also temporarily zero in the 2 frames after a game INIT/START
  (trace boundary frames f0/f2; start_during_play f1/f3) — an INIT artefact, not gameplay.

---

## 4. Sky clouds (PMG players 0-3) and the HPOS takeover

### 4.1 Clouds (***verified***)

- Shapes: 8-byte blobs at `$0945/$094D/$0955/$095D` copied at INIT to `$341C/$351C/
  $3620/$3720` (PMG pages $34-$37). Shapes as hex: 00 7B FF FF FF FF 7F 3B | 00 BC FC FE
  FE FE FE DC | 03 77 FF FF FF FF 7D 38 | 8E DF FF FF FF FE DC 00. Drawn 16×8 px each
  (bit×2 px). Extracted: `clouds_4x16x8.png`.
- Positions: **x = (HPOS − 48)*2** with HPOS = `$303B/$303C/$303D/$303E` for P0..P3,
  **y = 12..19** for P0/P1 (shape offset $1C) and **y = 16..23** for P2/P3 (offset $20).
  Initial HPOS $40/$48/$C0/$C8 = 64/72/192/200 (x 32/48/288/304); frame y drift:
  `$11BE` when `$14 & $FF == 0` (every 256 frames): `$303B/$303C += 1`, `$303D/$303E −= 1`
  → clouds drift inward by 2 px per 16.3 s. Verified: play_idle cloud HPOS changes once
  (+1,+1,−1,−1) at f198 → x 34/50/286/302 at f412; play_fire f712 HPOS 67/75/189/197.
- Colours: COLPM0/1 = **$0C** (light grey), COLPM2/3 = **$0E** (white) — the top-of-frame
  OS shadow values; DLI2 only turns COLPM gold at y=32. Because the cloud pixels end at
  y=23 they always show grey/white. Prior $11 bit 4 → behind the playfield (visible over
  the plain sky/hills only; the playfield cloud/hill art hides them where it is opaque).
- They are **not** interactive, not hit, not scroll-related. The old "boat X/surface
  boat" naming in `atari_symbols.md`/`ATARI_RE_SPEC.md` §6.5 is wrong.

### 4.2 The same four players carry P1's shots (***verified***)

- VBI (`$0992`) writes HPOSP0-3 = $303B-$303E; DLI3 (`$1453`, at frame y=41/42) overwrites
  HPOS0/1 with `$302F/$3030`, HPOS2/3 with `$3031/$3032` (P1 shot X). From then on the
  players are P1 shot sprites; P0 shots are the four missiles (`HPOSM0-3` = `$302B-$302E`,
  written in the VBI `$0A2C`).
- Consequence for the Atari: the clouds are only visible because their scanline range
  (12..23) is above DLI3; P1 shots use the same shapes range, so a *cloud* is never
  visible below y=24. The game relies on the P1 shot glyphs replacing the cloud art
  (pages $34-$37) below y≈43.

---

## 5. Player boats, shots, banner

### 5.1 Player boats (***verified***)

- Playfield rows 21-24, two 64×16 composites, 8 glyph columns each:
  left (P0): row A codes at `$2C5A+12` = `B8 B9 BA B9 BB B9 B9 BC`, row B at `$2C8A+12` =
  `BD BE BE BE BE BF BE C0` (inverse → black hull, $24 brown, $04 grey, PF3 $00 black);
  right (P1): row A at `$2CAA+28` = `38 39 3A 39 3B 39 39 3C`, row B at `$2CDA+28` =
  `3D 3E 3E 3E 3E 3F 3E 40` (normal → gold $2A, grey $04, brown $24). PNGs:
  `player_boat_left_64x16.png`, `player_boat_right_64x16.png`.
- y (***verified***): P0 = DL rows 21-22 = visible rows 20-21 = frame y 160..175;
  P1 = DL rows 23-24 = visible rows 22-23 = frame y 176..191. (Glyph line 0 of the top
  row is empty for the towers; measured tower tops at y=160 and y=176.)
- x: the row is scrolled by the same `$1277` helper. The art code cells sit at template+44
  again: left sub at row 21 `$2C5A` + 12 chars? — the fixed screen cells: left row A
  `$2C5A+12` = `$2C66` is template+12, i.e. the LMS window starts 12 chars before the art;
  with the visible window offset 4 chars (32 px prefetch) the art left edge is
  (12−4)*8 = 64 px at k=0, c=0. Since the scroll helper moves 2 px per player step in the
  same direction as the player X (1 unit/frame), the art is at
  **x_left = 2*$308D − 128 (P0), 2*$308E − 128 (P1)** (k and c track X exactly: verified
  at f412 X=96 → 64, X=160 → 192; play_move f112 X=$37=55 → −18; ditto after right).
- Player X: `$308D/$308E` init $60/$A0, ±1 per frame while the stick is held, clamps
  $37..$C8 (55..200). The scroll helper is called every frame the player moves with the
  same step (so x changes by ±2 per frame). No vertical movement. Each player has its own
  row pair (P0 rows 21-22, P1 rows 23-24); P1's art stays at its fixed cells and the
  moving frame-relative position comes from X and the row scroll (initial frame x = 192
  for P1, 64 for P0; row-relative code positions 12 and 28).
- Draw order: the sub row is playfield; shots are PMG behind playfield → a shot glyph
  hidden under the sub art is not visible (observed: shot at X=$60 overlaps the left
  sub's tower at y≈160: hidden).
- The shots leave from the boat's centre: shot frame x = (X−48)*2 (HPOS=X), art left =
  2X−128, so shot x = art left + 64.

### 5.2 Shots (***verified*** except the P0 colour, §10)

- Slots 0-3 = P0 → missiles M0..M3; slots 4-7 = P1 → players P0..P3. Slot state: life
  `$3023+s`, X `$302B+s`; one-frame shadow of the lives `$3013-$301A`.
- Glyph position: the shot glyph (8 bytes) is written into the page at file offset =
  **previous-frame life shadow** (`$3013+s`) for P0 (block `$0A8C-$0AD5`) and at
  `$3017+s` (P1 lives' shadow, block `$0A3E-$0A80`) for P1, each frame in the VBI; old
  glyph pixels are cleared first. Frame y of the first glyph line = offset − 16.
  Newly spawned shot: glyph appears one frame after the spawn record (f13 spawn → glyph
  at f14 → visible from f14's display). Life decays 2/frame (wobble ±1) → shot rises
  ≈2 px/frame.
- Glyph shape (source `$1F42`/`$1F4A`/`$1F52`, 8 bytes each): life ≥ $90 → `FF FF FF FF
  FF 00 00 00`; $68..$8F → `AA AA AA AA AA 00 00 00`; < $68 → `AA AA AA AA 00 00 00 00`.
  P0: masked per slot with `$1F76+X`/`$1F7E+X` (set/clear masks 03,0C,30,C0 / FC,F3,CF,3F):
  slot s uses bits 2s..2s+1 of the byte → the 2-bit M-s value; P1: block 1 stores
  `shape & $C0` (only pattern-3 pixels) into the slot's player page.
- Frame x: P0: (X−48)*2 .. +3 (missile 4 px); P1: (X−48)*2 .. +15 (player 16 px).
  Fill patterns: `FF` → filled 4 px (P0) / 16 px (P1); `AA` → 2-px vertical dashes on the
  left of each missile / ("&C0" on players gives `80` → left 2 px of the 16-px player);
  life < $68 removes the 5th line. Observed dashes: 2 px wide × 4-5 rows.
- Colour: P0 shot pixels are **black ($00)** in every captured frame (reload_lock f112/113:
  three dashes at x=104..105 y=66..69, 83..86, 109..113; end f712: y=110..114; the first
  shot at y≈154 is hidden behind the left sub's tower); P1 shot pixels are **gold ($2A)**
  (p2_fire f640: x=232..233 y=111..115). The mechanism for the P0 black is not explained
  by the captured registers (COLPM0-3 = $2A at the sample); see §10. Implement as observed.
- 8 slots multiplexed on 4 missiles / 4 players; a slot's X is written at fire time and
  is fixed for the shot's life.

### 5.3 Type-7 banner (***verified*** structure; not screenshot-verified, see §8)

- Spawn of slot-1 type 7 in play: `$30A5 := $20`; DL rows 19-20 bytes `$054C-$054F :=
  44 E6 26 84`: row 19 = mode-4 LMS $26E6, row 20 = mode-4 (chained LMS = $270E); the
  block-letter row at $26E6 (`C0 C1 C2 C3 C4 C3 C5 C3 C6` at chars 12..20) and $270E
  (`C8 C9 CA CB CC` at chars 12..16) is displayed with CHBASE $20 (the mode-2 charset
  interpreted as 2-bit mode-4 glyphs) over frame y 144..159. When the countdown reaches
  0 the DL returns to `42 96 26 82` (mode-2 $2696 rows, blank in play).

---

## 6. Static background vs runtime objects

- Static: sky bands, hills/sun/clouds art (DL rows 3-6), water colour bands, the type-7
  banner row content when shown, HUD labels/digits (mode 2, runtime digits), the wave-row
  *strip data* itself (the strips are static; only the LMS and the counter change and the
  explosion records overwrite cells temporarily).
- Runtime: which target art is in the target cells, target LMS/counter, wave LMS/counter
  (no cell changes except burst overwrites), sub art (static cells, moving LMS/counter),
  sub X, cloud HPOS, all shot glyph bytes and life/X, banner DL patch + countdown, HUD
  digits.
- The NES port's play BG must therefore **not** contain the ship, mine or sub art: those
  rows must be blank water/sky so the runtime object layer can draw them.

---

## 7. NES render recipe (0.8×, 60 Hz)

Geometry: `x_nes = round(4 * x_atari / 5)` (the port's accepted mapping
`x_atari = floor((x_nes + 0.5) * 5 / 4)`); `y_nes = y_atari + 8` (port convention:
gameplay row r → y = 8 + 8r; NES play frame is 256×216 starting at y=8). All Atari y in
this section remain in frame coordinates. Play BG: sky/hills/water bands + HUD only; the
rows used by objects (target 48..95, mine 96..143, banner 144..159, subs 160..191) must
be plain water in the generated scene. The BG's water bands must move with the DLI jitter
if the port wants exact bands (the port's current static bands already accept this as a
documented residual); the object layer does not depend on the band boundaries.

### 7.1 Per-object art assets (extracted by the tool; all from charset $3800)

| asset | pixels | NES tiles | palette (GTIA→NES as allocated in STAGE3 §13) |
|---|---|---|---|
| ship type 1/2 | art box 56×16 (top 56×8 + bottom 56×8; draw 45×13 at 0.8×) | 6 cols × 2 rows = 12 (8×8) or 6 sprites in 8×16 mode | 0 water (transparent), 1 brown $24→0x07, 2 grey $04→0x2D, 3 gold $2A→0x27 |
| ship type 3/4 | same | same | same |
| ship type 5/6 | 32×16 → 26×13 | 4 cols × 2 | same |
| ship type 7 (3 frames) | 40×16 → 32×13 | 4-5 cols × 2 | inverse art: 0 water, 1 brown, 2 grey, 3 black $00→0x0D |
| explosion 8 | 40×16 → 32×13 | 5 cols × 2 | same as ships |
| explosion 9 | 16×12 → 13×10 | 2 cols × 2 | same |
| explosion $A | 32×14 → 26×11 | 4 cols × 2 | same |
| mine (per pair) | 16×12 → 13×10 | 2 cols × 2 | black 0x0D over water, transparent pad |
| cloud (4 shapes) | 16×8 → 13×6 | 2 cols × 1 | $0C/$0E → 0x3D (cloud grey) over sky |
| sub left / right | 64×16 → 51×13 | 7 cols × 2 | left: black 0x0D, grey 0x2D, brown 0x07; right: gold 0x27, grey 0x2D, brown 0x07 |
| shot P0 | 4×5 → 3×4 | 1 | black 0x0D |
| shot P1 | 2 px of a 16-px player → 1-2 px wide, 4-5 tall | 1 | gold 0x27 |
| banner (type 7) | as rendered from the DL patch | (BG row 152..167) | gold/grey/brown |

The 0.8× frames are computed once per art set from the extracted PNGs (same resampling as
the title/sub art: nearest source column `x_atari = floor((x_nes+0.5)*1.25)`); art PNGs
in `assets/atari/extracted/play_objects/` are the original 1:1 pixels with pad columns
transparent. Padding columns are not drawn.

### 7.2 Recommended mapping (OAM budget)

Use **8×16 sprites** for all moving play objects; the static BG carries only water. Then:

| object | sprites (8×16) | update |
|---|---|---|
| clouds (4) | 4 (one per cloud, 13 px wide) | x += 1.6 every 256 frames (fixed point: 2 px, 1 px alternating: 1.6→ use 2,1,2,2,1… or simply 2 px every 256 frames = 0.8 px error, invisible); y fixed 20/24 (frame 12+8, 16+8); palette cloud |
| ships (3 slots) | ≤ 6 per slot (types 1-4), 4 (5/6), 4 (7), 2-5 for 9/$A | x from §2.2 scaled: x_nes = round(0.8*(320+2c−8k+8*pad)); step 1 px every 2nd frame (types 1-4,7) or 2 px every frame (5/6) with 1.6→2,2,2,2,1 cadence; switch art set at spawn/hit/ctr thresholds (§2.4) |
| subs (2) | 7 each (51 px wide) | x_nes = round(0.8*(2*X−128)); X ±1 per held direction per frame → 1.6 px/frame: move 2 px on 4 of 5 frames, 1 px on the 5th (or use 8×8 14-sprite layout already implemented: 28 sprites) |
| shots P0 (≤4) | 1 each (3 px wide) | y_nes = shadow_life − 16 + 8; x_nes = round(0.8*(X−48)*2); hide when life 0 |
| shots P1 (≤4) | 2 each (13 px wide) | same x/y formulas; glyph = shape & 0xC0 left column |
| **total worst case** | 4 + 18 + 14 + 4 + 8 = **48 ≤ 64** | |

Sprites per scanline (8×16 mode): ships ≤6 (bands separate: 56..71, 72..87, 88..103 in NES
y), clouds 1, shots 1-2, subs 7 each = up to **14** on lines y 168..191 *if the two subs
overlap horizontally*. That is the one budget risk: when both subs are near the centre
(P0 x_left up to 272, P1 x_left down to −18 at 1:1, i.e. they can cross), 14 sprites/line
exceeds the NES limit and the lowest-priority sprites drop. Mitigations: (a) put the subs
on BG pre-shifted strips (7 cols × 2 rows × 5 fine phases = 70 tiles per sub, 140 tiles
total — fits if CHR allows; sub x moves in 2-Atari-px steps so 1.6 px phases → 5 phases
per 8 px is enough for 1-px quantisation), or (b) accept occasional dropped sprites in
the overlap case and document it. Recommended: keep ship/cloud/shot art in CHR as 8×16
sprite columns (per type: 6 columns × 2 tiles = 12 tiles; 6 ship art sets + 3 explosion
sets + 4 clouds + 2 subs + 2 shots ≈ 150 tiles ≈ 1.2 KB) and evaluate (a) only if the
user sees sub flicker at the centre.
- Pre-shifted phases: none needed for sprites if the art is pre-scaled once and sprites
  move in whole NES pixels (the 1-2 px step error vs the exact 0.8× position is ≤1 px and
  matches what the title boats/subs already do). If exact sub-tile positions are wanted,
  the sprite columns need 8 horizontal phases (6 cols × 2 rows × 8 = 96 tiles per ship
  art set) — not recommended at this CHR budget; BG strips (option a) need 5 phases.
- BG tile budget: no new static tiles are needed for the objects; the 0.8× object art
  lives in the sprite pattern table.
- HUD/banner: HUD stays as is; the type-7 banner is a 13-col × 2-row block-letter strip
  at frame 144..159 (NES y 152..167) which can be streamed as BG tiles during the 32-frame
  window (it is not visible otherwise) — or as sprites if spare OAM; BG is cheaper.
- 60 Hz: all updates are simple accumulators (x step phase, sprite x, life/shadow glyph
  offset). The wave-row motion only needs a phase counter (step every 4th frame, or 8th in
  ENSIGN) and a per-pair k in 0..40 (cycle with the $307B wrap); mine x positions are
  computed from k/c each time they change (every 4 frames), 3-4 mines per pair → ≤12
  visible mines: 3 pairs × 2 sprites = 6 sprite-pairs per pair; 24 sprites worst case if
  all mines are sprites (but mines fit in the budget: 6-12 sprites > 48 total → over 64
  if ships+subs too). **Mines are better kept as BG strip tiles**: each pair is a repeating
  16×12 px (2×2 tile) motif at 80-px spacing, so the BG can hold 3-4 copies per pair as
  tiles and only the *fine* position changes every 4 frames (2 px step = 1.6 NES px).
  Streaming 4 copies × 2 tiles × 2 rows = 16 tiles per pair every 4 frames is 48 tile
  writes per step — acceptable if done with the existing dirty-tile queue, otherwise use
  pre-shifted 0.8× tile phases (5 phases × 2×2 tiles = 20 tiles per pair = 60 tiles total)
  and update the nametable only when the column changes (every ~5 steps). Recommend:
  mines as **pre-shifted BG tile strips** (5 phases, 60 tiles), ships/subs/clouds/shots
  as OAM 8×16; if gameplay-2 prefers fewer CHR tiles, mine sprites are 2 per mine and
  can be drawn from the same CHR tiles as the BG (≤4 mines/pair × 3 = 12 sprites; total
  48+12 = 60 ≤ 64 — still fits, but 8/line would need checking against the ships/subs).

### 7.3 Movement/animation update summary (60 Hz)

- Every frame: target aux/e4e/ctr update → when a step happens move that slot's x by ±2
  Atari px; sub X movement and row scroll are the same step (x changes 2 Atari px/frame
  while held); shots' lives decay → recompute y and art band; P0/P1 shot glyph swaps.
- Every 4th frame (($14 & 3) gate; port can use its own frame counter mod 4 with the trace
  phase): wave pairs step (pair 0/2 left, pair 1 right) 2 Atari px; increment/decrement
  their k within 0..40 (wrap).
- Every 256 frames (when $14 & $FF == 0): clouds drift inward 1 HPOS each (+1,+1,−1,−1).
- On events: spawn (art set + x start), hit (explosion art), type-7 spawn (banner DL patch
  + countdown + art thresholds), explosion despawn, shot spawn (glyph appears next frame).

---

## 8. Verification (actual tool output)

`python tools/play_objects_analysis.py` (deterministic, ~2 s on this host). Reconstruction compares
the full 320×216 GTIA frame rendered from the record's live state with the real Altirra
screenshot (screenshot at label L shows record L−1; $14 anchored on the drift frame):

```
verify play_idle    label   413 rec  412 $14=214: 0 / 69120 px mismatch
verify play_fire    label   113 rec  112 $14=170: 0 / 69120
verify play_fire    label   713 rec  712 $14=  2: 0 / 69120
verify p2_fire      label   641 rec  640 $14=186: 0 / 69120
verify play_move    label   113 rec  112 $14=170: 2 / 69120   (2 px, x=254..255 y=191, unexplained)
verify play_move    label   313 rec  312 $14=114: 0 / 69120
verify play_move    label   613 rec  612 $14=158: 0 / 69120
verify play_idle    label    13 rec   12 $14= 70: 0 / 69120
verify play_fire    label    14 rec   13 $14= 71: 0 / 69120
verify p2_fire      label    41 rec   40 $14= 98: 0 / 69120
verify round_idle_expiry label 13 rec 12: 0 / 69120
verify round_idle_expiry label 5884 rec 5883: 0 / 69120
verify start_during_play label 188 rec 187: 0 / 69120
verify start_during_play label 232 rec 231: 0 / 69120
verify bonus... label 41 rec 40: 0 / 69120
verify bonus... label 7855 rec 7854: 0 / 69120
verification: 15/16 play screenshots pixel-exact; total mismatching px 2
```

16/16 play-mode screenshots (15 exact + one 2-px residual) — includes target 0-2 art,
all three mine pairs, clouds, both player boats, P0 shot dashes (play_fire 113/713),
P1 shot (p2_fire 641), HUD and the type-7-free banner rows. Saved per primary frame:
`reconstructed_<scenario>_<record>.png` (GTIA→measured RGB) and `diff_*.png` (magenta =
mismatch).

Invariants (every play frame of play_idle 413, play_fire 713, play_move 613, p2_fire 613,
start_during_play 232): target row-buffer cells == the type table blob for all occupied
slots (incl. type-7 art frame by ctr and the 1-frame explosion-art lag) **0 failures**;
cloud shape cells == $0945.. sources 100 %; mine strip cells equal the $B5/$B6/$B7 pattern
except cells overwritten by explosion records (play_fire f607+, p2_fire f435+; e.g. 4F 50
/ 51 52) and the two post-INIT zero frames. Details:
`assets/atari/extracted/play_objects/invariants.json`.

Open verification gaps: (1) no screenshot exists of a type-7 banner frame (round_idle
expiry's screenshots are before/after its type-7 windows); the banner is decoded from the
live DL and charset and rendered by the tool, but its pixel match is
***hypothesis*** (structure: ***verified*** from the DL bytes/state). (2) The attract/
title frames (mode 1) are out of scope; the renderer skips them. (3) The 2-px play_move
residual is unexplained.

---

## 9. Files

- `tools/play_objects_analysis.py` — art extraction, invariant checks, frame renderer,
  position/motion dumps, verification. `python tools/play_objects_analysis.py`.
- `assets/atari/extracted/play_objects/`:
  `art.json` (all tables/pointers/codes/masks), `target_type_1..10.png`,
  `mine_16x12.png`, `clouds_4x16x8.png`, `player_boat_left_64x16.png`,
  `player_boat_right_64x16.png`, `positions.json` (object positions in the 4 primary
  frames), `motion.json` (per-play-frame target/mine/cloud/sub/shot motion for play_idle,
  play_move, play_fire), `invariants.json`, `verification.json`,
  `reconstructed_*.png`, `diff_*.png`.
- Charset glyphs: `assets/atari/extracted/charset_mode4.bin` ($3800) and the runtime
  image $2000-$23FF (mode 2, type-7 banner key row).

---

## 10. Open questions / hypotheses

1. **P0 shot colour.** Observed black ($00) in every captured frame; the hardware path
   (missiles share COLPM0-3=$2A) does not explain it from the captured registers. Maybe
   the emulator/latch/priority detail. The NES should draw P0 shots black ($00→0x0D) and
   P1 shots gold ($2A→0x27) — ***verified by pixels***; mechanism ***hypothesis***.
2. **Mode-2 HUD ink.** Mode-2 lit pixels are (0,14,77) in the captures. The measured
   colour probe maps that RGB to GTIA $90, but no captured colour source holds $90 and
   the DLI12 stores $15B5/$15B7 (= $98/$00). Possibly an OS attribution/colour-probe
   caveat or a shadow not captured. Renderer uses the measured RGB; mechanism open.
    Not an object-layer item (the port's HUD already exists).
3. **DLI5/DLI8 jitter X**: derived from the $1594 loop and the `$14` phase; fits all 16
   screenshots with X = (($14>>4)&3) mapped 3→1. The exact handler-entry line offset is
   absorbed into the empirical landing lines (82/130 base); the model is ***verified by
   pixels*** for the tested frames, the VCOUNT convention (raw = VCOUNT−8) is
   ***hypothesis*** at the 1-line level.
4. **NES sub overlap**: 14 sprites/line when both subs overlap (8-limit). Mitigation
   options in §7.2; needs the user's playtest or a measured Mesen frame if it matters.
5. **Type-7 banner colour/CHBASE**: rows 19-20 mode 4 with CHBASE $20 (mode-2 charset
   glyphs as 2-bit patterns); the extracted banner render uses that; no screenshot check.
6. **Explosion-record timing**: burst cells seen for ≈8 frames at the hit X and then zero;
   the exact draw/restore frames are not modelled beyond the record countdown (the
   renderer uses the live screen RAM, so it is right for the tested frames).
7. **The `3045-$3062` explosion art lag** (1 frame) is modelled in the invariant, not in
   the NES recipe (refresh on type change happens the same frame in the state update).

---

## 11. What the current NES port does wrong (for the fix task)

- Targets: 8×8 single-colour grey glyphs at one row per slot (rows 7/9/11). The Atari
  draws 8-glyph × 2-row composites (48-56 px wide, 12-13 px tall) in visible rows 6-7,
  8-9, 10-11 with per-type art, gold/brown/grey colours, HSCROL motion 1-2 px/frame.
- "Surface boats": the port draws the cloud shapes ($0945..) as gold 8×8 sprites at rows
  14-17 from $303B-$303E. They are the four sky clouds at y 12..23 (grey/white, PMG
  players, nearly static). The lower-water objects the user calls "mines" are the
  scrolling wave-row glyph strips (§3): black 16×12 composites, 3 per pair, moving 2 px
  every 4 frames (ADMIRAL) in alternating directions, no state in RAM.
- Player boats: the port already uses the right art (left black sub / right gold sub) at
  0.8×; the Atari positions are x_left = 2*X−128 (the port's current clamp/x mapping
  should be re-derived from this; P0/P1 travel −18..272 px, 64 px wide, sub-centre =
  shot X).
- Shots: colours (P0 black, P1 gold), widths (P0 4 px, P1 16 px with `&$C0` pattern),
  life bands and glyph offset = shadow life (frame y = offset−16) as in §5.2.
- Target/mine/sub art must be removed from the generated play background; the BG shows
  only static water in those rows.




