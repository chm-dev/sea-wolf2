# Seawolf II — play collision specification (Atari → NES)

Analysis-only RE result for the round-3 collision bugs. Evidence: the golden traces
(`tests/data/atari_trace_*.json`), the extracted image
(`assets/atari/extracted/mem_0400_3BFF.bin`), the extracted charset
(`assets/atari/extracted/charset_mode4.bin`), the verified play-object model
(`docs/PLAY_OBJECTS_SPEC.md`, `tools/play_objects_analysis.py`,
`assets/atari/extracted/play_objects/`) and the disassembly
(`docs/atari_disasm_0400.txt`). Everything below is reproduced by
`tools/play_collision_analysis.py`; outputs in
`assets/atari/extracted/play_collision/`.

Claims are tagged ***verified*** (reproduced by the predictor against the traces, or read
directly from the live trace for every frame) or ***hypothesis***.

**Headline.** The Atari has no lane-band collision. The shot signal is the **GTIA
P/M-vs-playfield hardware latch**: the VBI copies `$D000-$D007` into `$3095-$309C`
(`latch[n]` = the PF collisions of the **previous displayed frame**) and clears it.
Byte `s` holds the OR of playfield-colour bits hit by the PMG object of shot slot `s`:
slots 0-3 are missiles M0-M3 (P0 shots), slots 4-7 are players P0-P3 (P1 shots). The
scan `$0CC7` then uses the **shot-life bucket** to pick target slot Y (Y<3, any
non-zero latch) or wave pair Y (Y>=3, requires latch bit `$08` = PF3 overlap) and
consumes the shot. A hit removes the ship; a mine hit is a *record* that replaces 5
character cells in the wave row with burst glyphs for 8 frames and then zeroes them —
the mine cells are destroyed, not restored. The port's proxy does neither the pixel
overlap nor the record path, which explains all four playtest symptoms.

---

## 1. Coordinates, state and timing

- ***verified*** Frame coordinates are 320×216 (raw screenshot x 8..327); visible row
  `v = 0..25` shows DL row `v+1`, row 26 shows DL row 0; y = 8v + line.
  Targets DL 7-12 = y 48..95; wave rows DL 13-18 = y 96..143; banner/message rows
  19-20 = y 144..159; subs DL 21-24 = y 160..191; HUD DL 25-26 = y 192..207.
- ***verified*** State records are post-VBI samples of frame n. `$3013-$301A` is the
  life shadow, `$3023-$302A` the shot life, `$302B-$3032` the shot X.
- ***verified*** VBI order relevant here (addresses in `docs/atari_disasm_0400.txt`):

  | # | site | effect |
  |---|---|---|
  | 1 | `$0992` | HPOSP0-3 ← `$303B-$303E` (the sky-cloud X; written before the drift) |
  | 2 | `$09B8-$09C3` | `$3095+Y ← $D000+Y` (Y=7..0), then `STA $D01E` (HITCLR) |
  | 3 | `$0A2C-$0A33` | HPOSM0-3 ← `$302B-$302E` (P0 shot X of the **previous** state) |
  | 4 | `$0A3E-$0A81` | P1 glyph block: clear old glyph, shadow `$3017+X ← $3027+X`, write shape & `$C0` at the new offset |
  | 5 | `$0A8C-$0AD5` | P0 glyph block: clear old glyph with `$1F7E+X`, shadow `$3013+X ← $3023+X`, write shape & `$1F76+X` (OR-ed) at the new offset |
  | 6 | `$0AD7-$0CC4` | movement, presentation, spawn |
  | 7 | `$0CC7-$0D76` | collision scan (uses `$3095+X` and `$3013+X+4`) |
  | 8 | `$0D7E-$0DC3` | record blit (`$12E3` twice per record) |
  | 9 | `$0DC6-$0DFB` | explosion timers |
  | 10 | `$0DFD-$0E3E` | player move (mode 0 only) |
  | 11 | `$0E40-$0EAB` | fire (mode 0 only), then decay `$0EAD` in every mode |

- ***verified*** `latch[n]` ($3095-$309C of record n) = GTIA PF collisions accumulated
  during the display of frame n-1. The display of frame n-1 shows the PMG glyphs
  written in VBI n-1 at offset `shadow[n-1]`, at the X of state n-1. A shot fired
  in VBI n appears first on display n+1 (glyph at `shadow[n+1] = life[n]`, X of
  state n); a consumed shot disappears on display n (the display after the scan
  VBI): the scan writes `$D004+X=0`
  (HPOSM) at `$0D70`, and P1 players read `$302F-$3032` live in the DLI at y≈41/42,
  which the scan has already cleared. The glyph byte at the old offset remains in PMG
  memory for one frame (because the scan runs after the glyph block) but is
  off-screen; the next VBI clears it. ***verified*** by 16,289 latch predictions.
- ***verified*** The scan's `v = shadow[x]+4` where `shadow` is the copy made in the
  *same* VBI (step 5/4), so `v = life[n-1]+4`. The colliding glyph was displayed at
  offset `shadow[n-1] = life[n-2]`; with the decay (1-2 per frame in this band) that
  puts the displayed top row at `y_top ≈ v - 18..19` and yields the empirical
  `y_top` ranges in §4.

---

## 2. Shot representation and per-frame pixel extents

***verified*** (state formulas reproduced by the predictor on all latch frames; the
render model is the pixel-verified one from `docs/PLAY_OBJECTS_SPEC.md` §5.2).

| slots | PMG object | position source | visible pixels | colour |
|---|---|---|---|---|
| 0-3 | missile M0-M3 | HPOSM_s ← `$302B+s` (VBI step 3); page `$33` | 2-bit field s of the byte at offset = shadow; 2 bits × 2 px = **4 px** field; `AND $1F76+s` (03,0C,30,C0) | black `$00` (observed) |
| 4-7 | player P0-P3 | DLI 3 (y≈41/42) HPOSP ← `$302F-$3032`; pages `$34-$37` | byte = shape & `$C0` → only bits 7/6 of the 16-px player, i.e. **left 4 px max** | gold `$2A` (observed) |

Shape source `$1F42/$1F4A/$1F52` (selected by the *shadow/life value*):

| shadow `s` | shape | rows | width on screen |
|---|---|---|---|
| `$90..$AC` | `FF FF FF FF FF 00 00 00` | 5 | **4 px** (missile bits 11 / player bits 11 of `C0`) |
| `$68..$8F` | `AA AA AA AA AA 00 00 00` | 5 | **2 px** (left half of the 4-px field) |
| `$40..$67` | `AA AA AA AA 00 00 00 00` | 4 | **2 px** |
| `< $40` or X = 0 | no glyph | - | - |

**Per displayed frame** (state record n): `y_top = shadow[n] - 16`;
`x_left = (shotX[n] - 48)*2`; rows/width from the table above; the glyph is visible
only where the playfield pattern is 0 (PMG behind playfield, PRIOR `$11` bit 4) but
**the collision latch ignores occlusion**. Therefore in all three ship-hit bands
(`y_top` <= 91; shadow <= 107) the shot is a **2-px wide dash**; the 4-px form only
appears at `y_top >= 128` (lowest wave pair, shadow >= `$90`). Exact per-frame extents
of all 8 slots for every play frame are in
`assets/atari/extracted/play_collision/shot_geometry.json`; the per-slot table is
`shot_extents.json`.

Example (***verified***, `events.json`): play_fire f226 hit slot 0 (missile) is
`x 96..97`, `y_top 59`, 2×4 px (shadow 75); p2_fire f188 hit slot 6 (player) is
`x 224..225`, `y_top 59`, 2×4 px (shadow 75). Bonus f1007 record slot 0 (missile) is
`x 96..99`, `y_top 128`, 4×5 px (shadow 144).

---

## 3. Playfield objects (what can be hit, and with which PF colour)

### 3.1 Target ships (DL rows 7-12) — ***verified***

- Type art tables (`$2556…$25E6`, `art.json`): 8 code columns × 2 rows; block left
  edge `x_box = 320 + 2c - 8k`; y = 48+16s (top) and 56+16s (bottom). Types 1-7 live,
  8/9/`$A` exploding; type 7 uses art A `$2596` (ctr<`$40`), B `$25A6` (ctr<`$80`),
  C `$25B6` (ctr>=`$80`); types 9/`$A` show the previous type's art while timer==8
  (one-frame lag). All art is in `assets/atari/extracted/play_objects/target_type_*.png`.
- PF colours: normal codes → pattern 1=PF0, 2=PF1, 3=PF2; inverse codes (bit 7) →
  pattern 1=PF0, 2=PF1, 3=PF3. Types 1-6/8 are normal; 7/9/`$A` are inverse.
- Opaque line usage ***verified*** (all 10 types): top row nonzero in lines
  1:2-7, 2:2-7, 3:0-7, 4:0-7, 5:4-7, 6:4-7, 7:1-7, 8:0-7, 9:4-7, `$A`:0-7;
  **bottom row nonzero only in lines 0..3 for every type** (y 56..59 of the slot).
  Lines 4..7 (y 60..63) are empty — this is why a shot one band lower never latches
  on the previous target's hull.
- Opacity masks (64-px rows, PF3 pixels marked) for the NES software test:
  `assets/atari/extracted/play_collision/masks.json`.

### 3.2 Lower-water mines (DL rows 13-18) — ***verified***

- Codes: top row `B5 B6` (inverse glyphs `$35/$36` → **PF3**), bottom row at x+8
  `B7` (inverse `$37` → PF3). Composite **16×12**, opaque bbox x 2..11 (10 px) ×
  y 0..11; the NES sprite art is the 0.8× resample of that 10×12 box (8×12). Masks in
  `masks.json` (`mine.rows`, 12 rows of 16-bit masks, all PF3).
- Position: `x(B5 cell) = 8*(cell - LMS_top) - (32 - 2c)`, cells at template offset
  +47 (pairs 0/2) or -73 (pair 1) + 10n; in the port's terms
  `x = 8*(off - k) - 32 + 2c + 80n`, `off = 47` (pairs 0,2) / `-73` (pair 1),
  `k = LMS - template` (0..40 / -40..0). Pair p y = 96+16p.
- No per-mine RAM state except the screen cells themselves; a record (below)
  overwrites five adjacent cells of each row, which erases mine pixels in them.

### 3.3 Sky, clouds, banner, subs — ***verified*** unless noted

- Sky/picture rows DL 3-6: lines y 16..24 have **0 opaque pixels**, y 25..44 are the
  hill/sky art (opaque), y 45..47 are 0. The clouds (players at y 12..23) therefore
  never latch: play_idle/play_move latch is 0 on every frame. Live shots have
  `y_top >= 48`, so the sky art never latches either.
- Banner rows 19-20 (type-7 active): mode-4 inverse codes `$C0..$C6` at CHBASE `$20`
  → PF3 pixels. A shot crossing y 144..159 latches `$08`, but the scan guard
  `v >= $9E` skips it: observed play_fire f365-f372 `$3096 = $08`, cleared f373, no
  hit (predicted exactly; see `latch_frames.json`). Message rows are mode 2.
- Sub rows DL 21-24: inverse art (P0) with PF3 pixels. Shots only reach them at
  `y_top >= 144` → scan guard skips. Sub art never causes a hit.
- Mode-2 lit pixels are assumed to be PF1 (`$02`) — ***hypothesis***; mode-2 rows
  19-20 and 25-26 are blank in every play frame and unreachable by live shots, so
  this is not exercised.

---

## 4. The collision rule

### 4.1 Latch bits

***verified*** — predicate reproduced byte-exactly on every play frame (16,289) and
on the 14 INIT frames inside play traces (14/14):

```
latch[s] = OR over all displayed (y, x) of bit(pf(y,x)) where PMG_s is on at (y,x)
bit: pattern 1 -> $01 (PF0), 2 -> $02 (PF1), 3 -> $04 (PF2 normal)
                    3 -> $08 (PF3 inverse code)
```

- PMG "on" = the displayed glyph bit of §2 (2 physical px per bit; shape masks as
  listed). P0 and P1 have the same pixel extents (2 or 4 px wide, 4 or 5 rows).
- PF pattern 0 (BK) does not latch. Hidden-behind-playfield PMG pixels still latch
  (only the PF pattern matters). P/M colour does not matter. Only P0's missiles
  read M0PF-M3PF and P1's players read P0PF-P3PF; the sky clouds share the player
  objects but are above the DLI and over BK, so they add nothing.
- Example: play_fire f226 — slot 0 (missile) at x96..97, y59..62 overlaps target 0
  type 4 code `$0F` (line 3 of DL row 7, PF2) → latch `$04`; p2_fire f188 — slot 6
  (player P2) at x224..225, y59..62 overlaps target 0 type 3 → `$04`; p2_fire f694 —
  slot 6 latch `$02` (PF1); bonus f1120 — latch `$03` (PF0+PF1) — ***verified***.

### 4.2 Scan (`$0CC7-$0D76`) — ***verified***

For X = 7..0:

1. `latch[X] == 0` → skip.
2. `v = shadow[X] + 4`; `v >= $9E` → skip (shot too young; the displayed glyph is
   at y = shadow-16, so this excludes `y_top >= ~138`, i.e. banner/sub rows).
3. `Y` = largest index with `v >= $1F5A[Y]`, table `40 50 60 70 80 90`; none → skip.
4. `Y < 3` (hit path): `target[Y].type >= 8` → skip; else hit target Y
   (regardless of which latch bits/the X — the latch is already a pixel test).
5. `Y >= 3` (record path): requires `latch[X] & $08` (PF3 = mine art); else skip.

Bucket table vs displayed shot (***verified*** by the trace events): the displayed
`y_top = shadow[n-1]-16` at the hit frame is, per bucket Y,
Y=0: 52..59 (observed), Y=1: 65..75, Y=2: 84..91, Y=3: 94..107, Y=4: 109..123,
Y=5: 128..138. Target slot Y art occupies 48+16Y..63+16Y; wave pair Y-3 occupies
96+16(Y-3)..111+16(Y-3). Because every art block's trailing lower lines are empty
(target bottom lines 4..7, mine B7 lines 4..7) and live shots have
`shadow >= $40`, **the only opaque art an alive shot can overlap is the art of the
bucket's own band**; all 48 predicted hit events collide inside target slot Y's
DL rows and all 74 record events inside wave rows (the `collisions` class in
`latch_frames.json` is `target_art` for all 48 event frames, `wave_rows` for all
74 record frames, `banner_or_message_rows` for the 8 no-event frames). Cross-band
latches never occurred in the goldens.

### 4.3 Hit vs record decisions

- Target hit (***verified***, 48/48 events): `latch[X] != 0` + bucket Y<3 + target
  type <8. Effects at that VBI: `target.timer=8` (`$3057+Y`), `target.dir=0`
  (`$3051+Y`), BCD score add `SCORE_TABLE[type]` (`$11D5` = `00 01 01 03 03 05 05 10`)
  into `$04C2+(X>>2)` with carry into `$04C0+(X>>2)`, `target.type=8` (`$3048+Y`),
  shot X and life → 0 (`$302B+X`, `$3023+X`), `$D004+X=0`, `$3085=$20`. The
  explosion timer block later in the same VBI decrements timer 8→7, so record n shows
  type 8/timer 7. Then type 9 at +7, `$A` at +15, despawn +23, type 7's banner etc.
  (see `docs/atari_models.md` 4a/4b).
- Record (***verified***, 74/74 events): bucket Y>=3 + latch bit `$08`. Effects:
  `delta = ((shotX-$20) & $FF) >> 2`; `rec = word at $051F + $15D4[Y] + delta`
  (`$15D4` = 0A 10 16 1C 22 28 32 32; the word is the live DL LMS of the bucket's
  top row); `rec_bucket[X]=Y`; `rec_life[X]=$10`; shot X/life → 0; `$3085=$20`.
  No score, no target change. The blit (`$0D7E`) then, for slots 7..0 with a
  non-zero pointer pair, calls `$12E3(C4=rec-2)` and `$12E3(C4+$28 if bucket==4
  else C4-$28)`. `$12E3`:
  - `rec_life != 0`: decrement life; write `00 4F 50 00 00` at C4..C4+4 and
    `00 51 52 00 00` at C4+$A0..C4+$A4 (top row / bottom row of the wave pair).
  - `rec_life == 0`: write five 0 bytes at both places; clear the pointer pair
    (bucket byte stays). Cells are **not** restored: the mine cells at these
    addresses are destroyed until the next round INIT reloads the strip.
  Creation draws twice in the same VBI ($10→$0E), two calls per following VBI:
  a record lives 8 displayed frames (creation frame + 7) and its cells are zeroed
  on the next VBI. ***verified*** by exact screen-RAM prediction: 13,260 cell bytes
  over all play frames, 0 mismatch. Examples: play_fire record f607 slot 3 bucket 4
  ptr `$2A1D` → C4 `$2A1B`: top `00 4F 50 00 00`, bottom `$2ABB`:
  `00 51 52 00 00`; second call `$2A43` (+$28) and `$2AE3`; cells visible f607..f614,
  zeroed f615 (`events.json` gives all addresses and the clear frame). p2_fire f435
  slot 5 bucket 3 → cells `$28B2..`, clear f443; f436 slot 4 bucket 5 → `$2B32..`,
  clear f444. play_fire f661 slot 1 bucket 5 (4-px shot) clear f669; f663 slot 2
  bucket 3 clear f671.
- A shot that latches but whose bucket's target is already exploding (type >=8) is
  skipped and not consumed; it continues up. A shot with no overlap sets no latch and
  passes straight through (X-disjoint or empty lane). Mines trigger only with PF3
  overlap of *intact* mine cells; the burst glyphs 4F/50/51/52 are normal codes
  (PF2 = `$04`, not `$08`), so a shot crossing an active burst cell without touching
  an intact mine pixel does not record. `latch & $08` is the mine test.

### 4.4 Why the current port mis-hits — ***verified from source***

`src/objects.c` `ob_collision_scan` (lines 167-230) and `ob_records_blit`
(244-248):

1. Pass 1 (174-189) has no X/pixel test. `sw_st[ST_SHADOW+x]==0` is the only
   visibility check, and it rejects only v>=0x9E; the latch is set when
   `Y < 3 && sw_st[ST_T_TYPE + y] < TYPE_HIT`. **An empty target slot has type 0
   (<8), so it is treated as a live target.** Every shot reaching the lowest ship
   band (bucket 2, target slot 2) therefore latches, pass 2 "hits" slot 2, consumes
   the shot (and even sets type=8 on the empty slot), so shots never continue to the
   upper lanes; a live ship in the band is destroyed regardless of X.
2. The record path is disabled: pass 2 does `if (y >= 3) continue;` (line 199) —
   mines can never be hit.
3. `ob_records_blit` only decrements `ST_REC_LIFE`; no record is ever created, no
   burst glyphs are written, no cells are zeroed. The Atari's `$12E3` cell effect is
   completely absent.
4. Latch pass 1 computes the latch from the *current* `ST_SHADOW` (after
   `shadow_update`), i.e. it does not represent the previous display at all; it is
   purely a life-band proxy identical to the bucket that pass 2 recomputes.
5. Title (not collision but same round): `ob_players_move` (273-285) and `ob_fire`
   (288-305) lack the `$04C6` mode gate; see §8.

---

## 5. Validation (actual tool output)

`python tools/play_collision_analysis.py` (≈6 s, deterministic, no emulator).
Per play frame n of each scenario: predicted latch = pixel collision of state n-1
(playfield from `scr`+`disp`+HSCROL, pmgmem shapes, shot X; cloud HPOS from state
n-2), predicted scan from the latch, predicted record arrays/blit/cell writes and
score; compared with the observed `$3095-$309C`, target type transitions, record
arrays, `scr` bytes and score. INIT frames (`$3000` clear / START-held) are excluded
from the decision checks and listed.

| scenario | play frames | INIT excluded | latch match | nonzero latch frames | hits | records | cell bytes | mismatches |
|---|---|---|---|---|---|---|---|---|
| play_idle | 412 | 1 | 411/411 | 0 | 0 | 0 | 0 | 0 |
| play_move | 612 | 1 | 611/611 | 0 | 0 | 0 | 0 | 0 |
| play_fire | 712 | 1 | 711/711 | 12 | 1 | 3 | 540 | 0 |
| p2_fire | 613 | 2 | 611/611 | 6 | 3 | 3 | 480 | 0 |
| round_idle_expiry | 5942 | 1 | 5941/5941 | 0 | 0 | 0 | 0 | 0 |
| start_during_play | 231 | 4 | 227/227 | 0 | 0 | 0 | 0 | 0 |
| bonus_two_player_highscore | 7781 | 4 | 7777/7777 | 110 | 44 | 68 | 12240 | 0 |
| **total** | **16303** | **14** | **16289/16289** | **128** | **48** | **74** | **13260** | **0** |

- Observed == predicted latch bytes on every compared frame; the 14 excluded INIT
  frames also matched (14/14), so all 16,303 mode-0 frames match. Non-zero-latch
  frames: predicted 128, observed 128; 120 carry an event (48 hits + 74 records,
  2 frames carry 2 events), 8 are the banner frames play_fire f365-f372.
- Hit sets (slot → target) equal observed target-type→8 transitions on all frames;
  hit scores (BCD) equal observed score deltas on every hit frame; no other score
  change exists in the compared frames.
- Record sets equal observed record creation on every frame; predicted record arrays
  (`$305A-$3079`) equal observed on all 16,289 frames; cell writes match observed
  `scr` bytes 13,260/13,260.
- Mismatches: none. No mismatch list to report. The only non-collision changes seen
  were the INIT frames (listed per scenario in `validation.json`).
- Files: `validation.json` (counts + examples lists, all empty),
  `events.json` (every hit/record: frame, slot, target, type/bucket, latch byte,
  shot extents, score add or record pointer/cells/clear frame), `latch_frames.json`
  (every non-zero latch: predicted/observed, scan v, target types, displayed shot
  extents, colliding pixels with source code/PF, scan events), `shot_geometry.json`
  (per-frame shot extents for all scenarios), `collision_rule.json` (all constants,
  glyph bitmaps, scan/record rules, title evidence), `masks.json`, `shot_extents.json`,
  `burst_glyphs_4F_50_51_52.png`.
- Evidence examples: play_fire f226 hit (latch `$04`, target 0 type 4, shot 2×4 at
  x96 y59, score +03); play_fire f365-f372 banner latch `$08`, no event; play_fire
  f607 record `$08`, bucket 4, ptr `$2A1D`, cells visible 8 frames, zeroed f615;
  p2_fire f188 P1 hit slot 6 target 0 type 3 latch `$04`; bonus f7818 is the second
  START INIT (score/record arrays reset; excluded and listed).

Reproduce: `python tools/play_collision_analysis.py` (or `--scenario play_fire`);
exit 0. `tools/collision_validate.py` remains the downstream-from-latch validator
(same 48+74 events, 0 mismatches given the latch); this tool closes the latch input
itself.

---

## 6. Implementation recipe for the NES port (gameplay-3)

Goal: replace the lane-band proxy in `src/objects.c` with (a) a pixel-overlap latch
computed from the displayed frame and (b) the exact Atari scan/record logic; gate
the title. All geometry below is in **Atari frame pixels** (320×216) and uses the
1:1 art masks in `assets/atari/extracted/play_collision/masks.json` (same data as
`play_objects/art.json` + charset `$3800`). Do not test against the 0.8× sprite
pixels; the Atari rules are the target.

### 6.1 Latch (§4.1) — compute once per displayed frame

The latch for the scan in frame n is the collision of the **state displayed at frame
n-1**, i.e. the state as it is at the top of `game_frame()` before `shadow_update()`.
Two equivalent placements:

- **Recommended:** at the end of the play-object draw pass (`playobj_frame()` in
  `src/nes/gfx_display_playobj.c`), after `ships_draw()`/mine updates, write
  `sw_st[ST_LATCH+0..7]`. All positions are already there: `po_ship_xb[s]` = target
  art-block left edge in Atari px, `po_wave_k[p]` = wave-row k, HSCROL counters
  `$300B-$300D`, target art id per slot (same logic as `ships_draw`, incl. type-7
  art frame and the 9/A one-frame lag), shot state `sw_st[ST_SHADOW+s]`,
  `sw_st[ST_SHOTX+s]`. The next `game_frame()`'s `ob_collision_scan` consumes it.
- Or mirror the `po_ship_xb`/`po_wave_k` trackers in the fixed bank and compute at
  the start of `game_frame()` before `shadow_update()` from the not-yet-updated
  state. INIT clears the block, so the latch starts 0 after every game start.

```
for s in 0..7:
  sh = ST_SHADOW[s]; X = ST_SHOTX[s]
  if (sh < 0x40 || X == 0) { latch[s] = 0; continue; }
  x0 = (X - 48) * 2;  y0 = sh - 16
  w = (sh >= 0x90) ? 4 : 2;  rows = (sh >= 0x68) ? 5 : 4
  bool art = false, mine_pf3 = false
  for each target slot t in 0..2 where occupancy and type art exists:
      xb = po_ship_xb[t];  yb = 48 + 16*t
      if bbox [x0..x0+w-1]x[y0..y0+rows-1] intersects [xb..xb+63]x[yb..yb+15]:
          if any target-art opaque mask bit in the intersection: art = true
          (for exact latch bytes also OR $08 when the overlapped pixel's pf3 bit is set;
           only the hit path uses those bits and it only tests != 0)
  for each wave pair p in 0..2 (y 96+16p..111+16p):
      if bbox rows intersect the pair:
          c = ST_HSCROL[3+p];  base = 8*(OFF[p] - k[p]) - 32 + 2*c   (OFF = 47,-73,47)
          for n in 0..7: xb = base + 80*n; yb = 96+16p
              test the 10x12 opaque mine mask (masks.json mine.rows) inside the
              bbox, using the cell content of the row (intact B5/B6/B7 cells only;
              cells overwritten by an active record's 00/4F/50/51/52 are NOT PF3)
              -> mine_pf3 = true
  latch[s] = mine_pf3 ? 0x08 : (art ? 0x01 : 0x00)
```

- Ignore rows y >= 144 (banner/subs): they can only set latch bits for shots whose
  next scan has `v >= $9E` and are skipped; clouds never overlap PF. (If exact
  `$3095` bytes are wanted for state parity, handle those rows too — they are
  inverse/PF art producing `$08` — but they cannot change any decision.)
- The target `xb` must be the *displayed* art position: `po_ship_xb` already is
  (spawn -64/320, ±2 per ctr step while dir is ±1, frozen when dir=0 after a hit).
  The y art mask must use the same art id the renderer draws (type 7 ctr frames,
  9/A lag). A hit in VBI n swaps the art to type 8 on the display of frame n, so the
  latch of display n uses type-8 art (mask from `masks.json` type 8).
- Shot slots 0-3 and 4-7 use the same bbox/mask (the P0 missile and P1 player glyphs
  both give 2 or 4 px wide as in §2).

### 6.2 Scan rewrite (`ob_collision_scan`, `src/objects.c`)

Delete the pass-1 proxy entirely and make pass 2 exactly the Atari scan:

```
for x = 7..0:
  lat = ST_LATCH[x]; if (!lat) continue;
  v = ST_SHADOW[x] + 4; if (v >= 0x9E) continue;
  Y = bucket(v) (largest with v >= sw_bucket[Y], 0..5); if (v < sw_bucket[0]) continue;
  if (Y < 3) {
      t = ST_T_TYPE[Y];
      if (t >= 8) continue;                  // exploding: skip, shot continues
      ST_T_TIM[Y] = 8; ST_T_DIR[Y] = 0;
      BCD score add sw_score_table[t] to player x>>2 (existing code is fine);
      ST_T_TYPE[Y] = 8;
      consume: ST_SHOTX[x] = 0; ST_LIFE[x] = 0;      // $0D6A/$0D6D
      ST_SFX_BOOM = 0x20;
  } else {
      if (!(lat & 0x08)) continue;           // must be PF3 (intact mine pixel)
      save shotX = ST_SHOTX[x] before clearing;
      delta = ((shotX - 0x20) & 0xFF) >> 2;  // 0..42
      // record: store (bucket=Y, delta, life=0x10) for the blit/rendering;
      // the Atari also stores rec_lo/hi = LMS_top + delta for the screen code
      // pointer; if the port keeps ST_REC_LO/HI it can store e.g. delta there or
      // mirror the DL LMS, but nothing else reads them except the blit.
      ST_REC_LIFE[x] = 0x10; ST_REC_BKT[x] = Y; (record cell state, see 6.3)
      consume shot X/life; ST_SFX_BOOM = 0x20;
  }
```

Note the Atari scan does not check `occ` — it only compares `type < 8`. With a
correct latch an empty target slot cannot latch (its art is not on screen), but keep
the exact test: should a latch arise from cross-band art, the Atari would set that
slot to type 8 and consume the shot; the NES port must do the same to be faithful.
Do not add an `occ` test in the scan.

### 6.3 Record blit, cells and rendering

- Record arrays (indexed by shot slot): bucket Y, delta, life `$10`. The Atari's
  `$12E3` per call:
  - if life != 0: life--; top-row cells at track-relative offsets
    `C4..C4+4 = 00 4F 50 00 00`, bottom-row cells at `C4+$A0.. = 00 51 52 00 00`
    (the +$A0 is the bottom row of the same wave pair, same character offset);
  - if life == 0: zero those 10 cells and clear the record (bucket stays).
  Two calls per frame: `C4 = rec-2` (character offset `delta-2` relative to the
  pair's top-row LMS), and `C4' = C4 + $28` if bucket == 4 else `C4 - $28`. A
  record created at VBI n is drawn twice in that VBI (life `$0E`) and lasts 8
  displayed frames; the clear happens on VBI n+8.
- `C4` is a character offset inside the wave row: the visible window is 40 chars
  starting at LMS+4, i.e. `rel = 4..43` are on screen; rel 0..3 are prefetch. In
  frame x: cell at rel occupies x = 8*rel - 32 + 2c. The '0' cells erase 8-px
  columns of the strip as well (they are part of the blast).
- Persistent effect: the 5 top + 5 bottom cells (and the second burst's 5+5) are
  overwritten for 8 frames and then **zeroed permanently** (until round INIT
  reloads the strips). The mine strip is not restored. The port must keep cell
  overrides per wave pair (2 rows × 44 chars, or a compact destroyed/burst cell
  list) and use them for both drawing and the §6.1 mine collision test:
  - before any record, the strip motif is the repeating 10-cell pattern: top cells
    with `rel ≡ 7 mod 10` = B5 (`$B5`), `rel ≡ 8 mod 10` = B6 (`$B6`), bottom
    `rel ≡ 8 mod 10` = B7 (`$B7`), everything else 0 (in the port's terms each mine
    is the 16×12 composite at x = base + 80n);
  - a cell holding 0/4F/50/51/52 is no longer mine art (PF2/burst or empty), so the
    collision mask for that cell must be dropped/replaced by the burst glyph's
    (non-PF3) opacity.
- Rendering: the burst codes are mode-4 glyphs 4F/50 (top row) and 51/52 (bottom
  row), normal (not inverse), pattern 3 → PF2. With the wave-row palette that is
  gold `$2A` over water `$96` on rows 13-16 (verified by rendering play_fire f607:
  pixels at x96..99, y112.. = `$2A`); at rows 17-18 the DLI sets PF2 = BK = `$98` at
  y >= 130+X, so most of a bucket-5 burst is invisible on the Atari (cells are still
  written). The bitmaps are in `burst_glyphs_4F_50_51_52.png` and `masks.json`
  (`burst_glyphs.glyphs`, 8×8 row masks; glyph 4F rows etc.). The cells are 8 px
  wide at Atari 1:1; for the port the 0.8×-resampled glyphs (like the other play
  art) or Atari-space cell painting can be used — the collision test above must use
  the Atari 1:1 cell content.
- Current NES mines are OAM sprites built from the 10×12 Atari mine box ×0.8. To
  draw the burst/holes faithfully the cleanest option is the BG tile-strip
  representation recommended in `docs/PLAY_OBJECTS_SPEC.md` §7.2 (5 pre-shifted
  phases + cell overrides); with sprites, hide/erase the mine sprite(s) whose cells
  are destroyed and draw the 4F/50/51/52 burst sprites for the 8 frames — the
  collision test must still use the cell model above. Memory: 3 pairs × 2 rows × 44
  cells is 264 B; a compact list of ≤ 8 records/cleared cells costs less. The
  current port has no record cell state — this is new state.

### 6.4 Consequences the port must exhibit (the playtest acceptance)

- A shot with no pixel overlap with the art of its band latches nothing: it passes
  through X-disjoint ships and empty lanes and can hit upper lanes; it is consumed
  only on a real overlap (target art in its bucket band, or intact mine PF3 pixel).
- A shot overlapping an exploding target's art (type >=8) latches but the scan skips
  and the shot continues.
- A shot overlapping target slot Y's art with bucket Y hits target Y: type→8, score
  by `$11D5`, boom; the shot disappears next frame.
- A shot overlapping mine art in wave pair p with bucket Y=3+p and latch bit 8
  creates a record: burst cells for 8 frames, cells zeroed after, shot consumed,
  no score, no mine state; later shots pass through those now-empty cells, and
  overlapping burst cells only (PF2) does not trigger another record.
- 2-player: slots 4-7 are the P1 players and behave identically (P2_fire f188 hit
  slot 6 target 0 type 3, latch `$04`; f435 slot 5 record bucket 3, etc.).
- Keep the existing VBI order in `game_frame()`: `shadow_update()` must run before
  `ob_collision_scan()`, and the latch must be from the previously displayed state.
  `ob_records_blit()` must run after the scan and before the explosion timers.

### 6.5 Title input gate (§8) — one-line fixes

- `ob_players_move()` (`src/objects.c:273`): `if (sw_os[OS_MODE] != 0) return;`
  (Atari `$0DFD-$0E00`: `LDA $04C6 / BNE $0E40` skips player movement).
- `ob_fire()` (`src/objects.c:288`): `if (sw_os[OS_MODE] != 0) return;`
  (Atari `$0E40-$0E45`: `LDA $04C6 / BEQ $0E48 / JMP $0EAD`; decay still runs
  afterwards in `game_frame()`).
- No other stick/fire read exists in the Atari image (`$0278` read only at `$0E08`
  and `$0E18`, `$0284` only at `$0E66`, all behind these gates).

---

## 7. Decision summary table

| situation | latch | bucket | result |
|---|---|---|---|
| shot overlaps target art of live target slot Y | any non-zero | 0..2 = Y | hit target Y: type 8, dir 0, timer 8, score += `$11D5[type]` (BCD), shot consumed, `$3085=$20` |
| shot overlaps target art of exploding/enemy-less slot | any | Y<3 | latch set, scan skips if type>=8 (shot continues); empty slot type 0 would be "hit" (never happens with a correct latch) |
| shot overlaps intact mine pixel (PF3) in wave pair p | `$08` set | 3+p | record: burst cells for 8 frames then zeroed; shot consumed; `$3085=$20`; no score |
| shot overlaps only burst cells | `$04` (PF2) or none | 3+p | no record (unless it also overlaps an intact mine PF3 pixel); shot continues |
| shot crosses type-7 banner (y>=144) | `$08` | v>=`$9E` | skipped, no event; latch is one-shot/cleared each VBI (banner example f365-372) |
| shot crosses sub art / sky | possible bits | v>=`$9E` / not reachable | no event |
| clouds | none (sky under them BK) | - | - |

---

## 8. Title input (fire/stick ignored in attract)

***verified*** from the extracted image and disassembly; the three title goldens
(`title_attract`, `title_option`, `title_select`) keep ammo/reload/cooldown/life/
boat-X/latch at their attract values on all 400 frames (tool check: 0 violations;
no fire/stick input was driven there, so the proof is the gates):

- **Player move (stick left/right) is skipped in attract**: `$0DFD-$0E02`
  `AD C6 04 D0 3E` = `LDA $04C6 / BNE $0E40`. `$04C6` is mode (0 = play, 1 =
  attract). `$0E40` is the fire block; if mode!=0 the fire block then jumps to
  decay, so both stick and fire are skipped. This also skips the player-row scroll
  calls of `$1277`.
- **Fire is skipped in attract**: `$0E40-$0E45` `AD C6 04 F0 03 4C AD 0E` =
  `LDA $04C6 / BEQ $0E48 / JMP $0EAD`. The decay (`$0EAD`) still runs (no shots
  exist, so it is a no-op).
- The only stick reads in the whole image are `$0E08` / `$0E18` `LDA $0278,Y`; the
  only fire read is `$0E66` `LDA $0284,X` — all inside the gated blocks. (Whole-image
  scan for the absolute/indexed `LDA $0278/$0284` forms; tool records the sites.)
- Console keys: START/SELECT/OPTION are read from GTIA `$D01F` (`$09D6..`) in the
  VBI/foreground and do work in attract — `title_select` presses SELECT at f60 and
  flips `$04C7` 3 frames later; `title_option` presses OPTION at f60 and flips
  `$04CE` at f63-64 with the rank row re-point at f85 (see `docs/atari_traces.md`
  §2). These must keep working on the title.
- **Port difference** (source read): `src/objects.c` `ob_players_move` (273-285) and
  `ob_fire` (288-305) have no `OS_MODE` gate, and `src/game.c` calls them every
  frame (lines 101-102). On the title a held fire therefore decrements
  `ST_AMMO`, sets cooldown/reload, writes shot life/X and `ST_SFX_SHOT` (the last is
  cleared by the attract branch in `game.c`, the others are not). `src/nes/nes_hud.c`
  streams the HUD in both scenes (comment lines 288-292) and renders the P0/P1 ammo
  pips from `ST_AMMO`/`ST_AMMO+1` (lines 157-166), so the visible result is the HUD
  pips changing on the title — exactly the user's report. Adding the two mode
  returns in §6.5 fixes it; no HUD change is needed (the title will then show the
  all-zero INIT gun state, as the Atari does).

---

## 9. Open questions / hypotheses

1. ***hypothesis*** Mode-2 text pixels latch PF1 (`$02`); the mode-2 rows are blank
   in all play traces and unreachable by live shots, so it is untested. (Mode-2 HUD
   ink colour is separately open in `PLAY_OBJECTS_SPEC.md` §10.)
2. ***verified only for play frames*** The latch model was validated on the 7 play
   scenarios. Attract/title PMG collisions (clouds over sky, any PMG over the title
   display list) were not modelled; clouds were verified non-colliding in play
   frames. During attract no shots are fired, so the scan has nothing to consume.
3. ***hypothesis*** Burst rendering in the NES port: the Atari draws normal-code
   mode-4 glyphs in PF2; with the BG/sprite scheme chosen in gameplay-2 the burst
   art colour is a rendering decision (gold `$2A` on rows 13-16 is the verified
   Atari colour; rows 17-18 are almost invisible on the Atari). Collision must use
   the cell content (PF3 only for intact B5/B6/B7 glyphs).
4. ***not modelled*** The round INIT reload of the wave strips (holes are gone
   after a new game); the traces show INIT frames with zeroed strip cells for a
   couple of frames. The port should reset record/cell-override state on INIT.
5. ***verified, code smell*** The scan does not test `occ`; a target slot with type
   0 can be "hit" if a latch exists, and the Atari sets type 8 on it. With a
   correct latch this does not occur in any golden, but the recipe keeps the Atari
   test to avoid inventing an `occ` rule.
6. The hardware latch's exact 8-bit values are only needed as `!= 0` (hit path) and
   `& $08` (record path); the predictor also reproduces the full bytes (01/02/03/
   04/08 combinations) with the PF-colour bit rule above. The P/M colour mystery
   (P0 black) does not affect collision.
7. ***not tested live*** A title run with fire/stick pressed is not among the
   goldens; the title-input finding is static (gates + read sites) plus the
   attract-state check on the existing goldens. The port fix is the two mode gates.
