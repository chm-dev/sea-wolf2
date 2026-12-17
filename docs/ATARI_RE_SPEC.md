# Seawolf II — Atari reverse-engineering specification (ATARI_RE_SPEC.md)

**Stage 1, step 7 of `PORTING_PLAN.md`.** Consolidated Atari spec produced 2026-12-16 by subagent
`s1-spec` from the existing Stage-1 docs/sources. This is a *reference* for the NES port: every
claim carries an explicit tag — ***verified*** or ***hypothesis*** — plus a pointer to the evidence
(source doc §, disassembly address, golden-trace field, validator output). No Atari source code was
used at any point; everything below comes from disassembly and live captures.

Source shortcuts used throughout — **SYM** `docs/atari_symbols.md` (+ `atari_symbols.json`);
**STA** `docs/atari_states.md`; **TRC** `docs/atari_traces.md` (§8 = second half); **MOD**
`docs/atari_models.md` (4a spawn/RNG, 4b collision, 4c movement, 4d flow, 4e sound state);
**AST** `docs/atari_assets.md`; **TXT** `docs/atari_text_fit.md`; **PAL**
`docs/atari_palette_fit.md`; **SND** `docs/atari_sound_inventory.md`; **FEAS**
`docs/FEASIBILITY.md`; **PLN** `PORTING_PLAN.md`; **DIS** `docs/atari_disasm_0400.txt`;
**VM** `tools/*_model.py` + `tools/*_validate.py`; **GOLD** `tests/data/atari_*.json` goldens
(incl. `atari_anchor_verify.json`); **IMG** `assets/atari/extracted/mem_0400_3BFF.bin` (the
`$0400-$3BFF` image, SHA-256 `c844b163…364e5d`).

## 1. Overview and how this spec was produced

**Target.** Seawolf II (Atari 8-bit, EPYX 1983; BALLY/MIDWAY copyright line on the title
*verified* from the extracted title text, TXT §2). XEX `xex/Seawolf II.xex`, 14,477 bytes,
SHA-256 `70ab562278a5f3216961924775b1b7fa2b5e90eada204e3e645a05f8a3914603` (*verified*, AGENTS.md /
SYM header; image provenance re-checked byte-exact by the asset pipeline, AST §2).

**Method.** RE-only, per `AGENTS.md`: (1) static disassembly of the extracted image
(`docs/atari_disasm_0400.txt`, base `$0400`); (2) live dynamic capture on Altirra via
AltirraBridge (AltirraOS 3.49, XL/XE mode, NTSC) — fixed boot recipe (NTSC config, `fresh()`,
`boot(XEX)`, 320-frame wait + ready check) and **real input only** (no pokes/forced state) in
steps 2-3 and 6 (*verified*, SYM §Evidence, STA header, TRC header, SND §0). Static claims are
[V-stat] (reachable disassembly + xref; unreachable blobs excluded and called out), dynamic claims
[V-live] (measured), guesses stay [H] = *hypothesis* here (*verified* convention, SYM legend).

**Verification chain.** Each stage consumed the previous one's evidence:

| Step | Artifact | Result |
|---|---|---|
| 1 address map | SYM, `tools/atari_verify_anchor.py` | 13/13 live anchor checks (GOLD `atari_anchor_verify.json`) |
| 2 state captures | STA, `tools/atari_states.py` | 14 scenarios, 69/69 checks, determinism: 2 full runs, 0-field diff, 18 identical screenshot SHA-256s |
| 3 per-frame traces | TRC, `tools/atari_trace.py` | 11 scenarios, 22,071 recorded frames, 83/83 checks, 27 PNGs; two fresh-server full runs: 0 differing fields across all 11 JSONs, 27/27 identical SHA-256s |
| 4 validated models | MOD, six `tools/*_model.py` + five `*_validate.py` | 5/5 validators exit 0, 0 mismatches over 463,260 + 2,007,460 + 2,123,718 + 1,542,240 + 88,284 compared bytes |
| 5 asset extraction | AST, `tools/extract_atari_assets.py` | `--verify` PASS: manifest (48 files), 37 byte-exact round-trips, XEX provenance, determinism |
| 6 live sound inventory | SND, `tools/atari_sound_trace.py` | 6 scenarios / 5,250 frames, 15/15 self-checks; one systematic correction vs 4e (pre-decrement SFX index, SND §3) |

**Tagging rules for this doc.** *verified* = supported by [V-stat] disassembly, [V-live] Altirra
capture, byte-exact asset extraction, or validator agreement against the goldens — the evidence
pointer says which. *hypothesis* = [H]: plausible, never promoted without a repeatable measurement.
Where earlier docs contradict each other, the **later correcting doc wins** and this spec points at
it (the corrections ledger is §9.2: attract-spawn targets, `$14`-does-not-gate-spawns, the
pre-decrement SFX index, rank re-point being a release-wait artifact, the timeout refinement, etc.).

**Scope exclusions, stated once here:** boot-time state before trace frame 0 is not modelled (all
models seed from frame 0); POKEY register values are not captured in the step-3 goldens (step 6 did
that separately); decision-internal ordering inside the one round-end VBI is observable only at VBI
granularity (TRC §7 residual); exact `$D20A` byte values are unrecoverable from traces (MOD 4a §6).

## 2. XEX / load / memory map

- **XEX layout** *verified* (SYM header; PLN §2.1): one load segment `$6380-$9C00` (14,465 bytes), run segment `$02E0-$02E1` = `$6380`, entry `$6380`. A relocator at `$6380` copies 56×256 bytes `$6400-$9BFF` → RAM `$0400-$3BFF` and jumps to `$0600`; the byte at `$9C00` is not copied.
- **Working image** = `$0400-$3BFF` (`assets/atari/extracted/mem_0400_3BFF.bin`, 14,336 bytes, SHA-256 `c844b163…364e5d`), round-trip re-verified against the XEX payload, AST §2. All addresses below are image addresses.

Region map (*verified* from SYM §1 unless marked; dense-detail rows are the port-relevant ones):

| Range | Content | Status |
|---|---|---|
| `$0400-$0432` | CIO/IOCB0 setup blob | unreachable legacy, *verified* |
| `$0433-$0505` | sparse unidentified data (63/211 nonzero) | identity **open**, §9 |
| `$0506-$051E` | trampoline (rewrites `$0A/$0B`, `$0E/$0F`) | unreachable legacy, *verified* |
| `$051F-$056E` | **active display list** (80-byte copy of `$2512` template; live header `70 70 F0 C4 F6 25 84 84 04 54`) | *verified* (SYM §1; GTIA DL window re-validated per-frame, MOD 4c window A) |
| `$053A-$054B` | page-flip strip, patched every attract frame from `$2500` | *verified* (SYM; MOD 4c §4) |
| `$054C-$0552` | DL entries of mode-2 rows 19/20 (see §3.5); type-7 banner re-writes `$054C-$054F` | *verified* (MOD 4c §6; `display_model_state.json` row_table) |
| `$0580-$05FF` | HUD/render buffer region (cleared each INIT; `$05B4` RELOAD label, `$05BC`-territory timer display) | *verified* (MOD 4d §5.7, TRC play_fire) |
| `$0600-$0869` | init + foreground loop code | *verified* (SYM §6-§8) |
| `$086A-$08C0` | title-music player; `$08C1-$0960` its pitch tables | *verified* |
| `$0965-$11D2` | **deferred VBI = the entire gameplay simulation** (VVBLKD vector) | *verified* (SYM §8) |
| `$11D3-$1243` | data/strings: `$11D5` hit-value table, `$11F1` bonus message, `$1204` rank table, `$1214` label table, `BONUS…` strings | *verified* (SYM §1; meaning of `$11D5` *verified* via STA §5.2/MOD 4b §6) |
| `$1244-$13EF` | helper subroutines (`$1244` msg copy, `$1260` BCD→chars, `$1277` row scroll, `$12E3` explosion draw, `$1343/$1358` BCD→display, `$136D` despawn/row reset, `$139E` 16-B copy) | *verified* (SYM §6) |
| `$13F0-$15A8` | DLI handlers + timing helper | *verified* (SYM §9) |
| `$15AC-$15B7` | palette color-mix source + VBI-mixed tables | *verified* (SYM/TRC §1 `dli` region) |
| `$15B8-$15D3` | DLI dispatch tables (hi/lo, 14 entries; all point at seeded handlers) | *verified* (SYM §9) |
| `$15D4-$15E3` | row-offset table `0A 10 16 1C 22 28 32 32 38 …` (+`$15DD` TYPE_DELAY, `$15E7` TYPE_DIR) | *verified* (SYM, MOD 4a §4; `$15D4[6]==$15D4[7]` duplicate oddity noted, §9) |
| `$15E4-$1997` | dense unidentified data (634/948 nonzero) | **open**, §9 (SYM §13 Q9) |
| `$1998-$1AA9` | legacy disk-menu loader (direct IOCB0, not DSKINV) | unreachable, *verified* (SYM §10/§11) |
| `$1AAA-$1FFF` | legacy display list + trailing data | unreachable, *verified* |
| `$2000-$25FF` | mode-2 charset region (CHBASE `$20` → `$2000`, 1024 B) | *verified* (SYM, TXT §1) |
| `$2500-$2FFF` | screen RAM: LMS targets `$25F6/$261E/$266E/$26BE/$2751/$2781/$2E66/$2E8E`, title double-buffers `$28A6-$2Bxx`, attract demo cluster `$27BE-$2855` | *verified* (SYM §1) |
| `$2D26-$2D75` | source of a second 80-byte init copy (`$070D`); mostly zero | *verified*; destination question **partially open**, §9 |
| `$3000-$30FF` | game state block (`$3000-$30B2` detailed in §4/§6) | *verified* (SYM §5.2) |
| `$3100-$32FF` | all-zero gap | *verified* |
| `$3300-$37FF` | PMG region (PMBASE `$30`); player shape cells `$341C/$351C/$3620/$3720`, missiles `$3300-$33FF` | *verified* (SYM §11.7, §4) |
| `$3800-$3BFF` | mode-4 charset (CHBASE `$38`), 1024 B | *verified* |

**Zero page** (*verified*, SYM §2-§3): `$0A-$0B` = `$0600` (restart target of the only indirect
jump `JMP ($000A)` at `$07B7`; live-probed), `$13-$14` = OS RTCLOK clock (`$14` frame counter —
see §8.3), `$4D` vestigial flag, `$4E-$4F` palette masks (never written in reachable code, **open**),
`$C0-$CD` scratch/pointer pairs (block copies, explosion ptr, bonus-msg ptrs), `$0200` VDSLST
(=`$13F0` each VBI), `$0222` live `$C00C` (**open**), `$0224` VVBLKD = `$0965` (installed via
SETVBV `$E45C`), `$022F` SDMCTL (`$3E`→`$00` at game start, effect **open**), `$0230-$0231` SDLSTL
= `$051F`, `$026F` GPRIOR = `$11`, `$0278/$0279` STICK0/1 shadows, `$0284/$0285` STRIG0/1 shadows,
`$02C0-$02C3` color shadows, `$02F4` CHBAS = `$38`, `$02FC` console-key latch (`$FF` idle, `$0A`
while SELECT/OPTION held).

**Hardware registers touched** (*verified*, SYM §4): HPOSP0-3 `$D000-$D003`, missile X `$D004-$D007`,
COLBK `$D01A` (6 sites; **`$D019` is never written anywhere** — earlier claim retracted, SYM §11.1),
GRACTL `$D01D=$03`, HITCLR `$D01E`, CONSOL `$D01F`, HSCROL `$D404`, PMBASE `$D407=$30`, CHBASE
`$D409`, NMIST acks, NMIEN `$D40E=$C0`, NMIRES `$D40F`, POKEY `$D200-$D20F` (see §7).

**Table inventory** (*verified*): 37 byte-exact table regions extracted with addresses in
`assets/atari/extracted/manifest.json` (`tables/`) — music pitches (`$08C1/$08E1/$0901/$0921`),
boat-X init (`$0941-$0944`), PMG glyph sources (`$0945/$094D/$0955/$095D`), score table (`$11D5`),
message/rank/label strings (`$11DF-$1243`, `$1F86`), palette mix (`$15AC-$15B7`), DLI chain
(`$15B8`), row offsets (`$15D4`), type delay/dir (`$15DD/$15E7`), shot/explosion shapes
(`$1F42/$1F4A/$1F52`), PM lane masks (`$1F76`), pointer tables (`$1E80`, identity **open** §9),
slot lookup (`$1F8F` = identity over 0-7), color init (`$1F61`), DLI colour sources (`$1F6A-$1F75`),
SFX envelopes/patterns (`$1EA2-$1F41`), DL template (`$2512`), boot DL window (`$051F`), page-flip
source (`$2500`), copy source (`$2D26`), full screen RAM (`$2500-$2FFF`).

## 3. Display

### 3.1 Geometry and rows

- Physical screen **320×216**, 40×27 character cells; 27 display rows (*verified*, PLN §2.2; row structure re-confirmed live, MOD 4c §2).
- Row map (*verified*, MOD 4c §2 + `display_model_state.json` row_table): rows 0-2 blank; rows 3-6 mode 4 without HSCROL; rows 7-18 mode 4 with HSCROL; rows 19-20 mode 2 text; rows 21-24 mode 4 with HSCROL; rows 25-26 mode 2 text.
- **Mode 4**: 4 logical px per cell (8 physical; 160 logical px across the screen); **mode 2**: 8-px cells, 2 colours, 320 logical px across (*verified*, PLN §2.2; charset geometry TXT §1).
- CHBASE: `$38` → charset `$3800-$3BFF` for mode-4 rows; `$20` → `$2000-$23FF` for mode-2 rows; switched mid-frame by DLI event 9/10/12, OS VBI restores `$02F4=$38` each frame start (*verified*, SYM §4, FEAS §2, MOD 4c §2-§3). Screen-code bit 7 = **inverse flag**, not a second glyph bank (*verified*, TXT §1, AST §1).

### 3.2 Display list, page flip, DLI schedule

- DL at `$051F` (SDLSTL), 80 bytes copied from the `$2512` template at INIT; **13 DLI flags**, nominal lines 24/32/40/48/72/88/104/120/136/152/168/184/200 (*verified*, FEAS §2, SYM §9).
- Attract page flip: `$09C6` copies `$2500+Y → $053A+Y` (Y=`$11..0`) when `$04C6 != 0`; the flip visible in frame N follows the mode of frame N−1 (**one-frame lag**, *verified*, MOD 4c §4).
- 13-event DLI schedule (handler / line / effect; *verified* — MOD 4c §3 measured table from `tests/data/atari_raster_events.json`, effects cross-read with FEAS §2):

| # | handler | line | effect |
|---|---|---|---|
| 0 | `$13F0` | 24 | COLBK ← `$1F73` (head: NMIST ack ×3) |
| 1 | `$140C` | 32 | COLBK ← `$1F74` |
| 2 | `$1428` | 40 | COLPM0-3 ← `$1F6A`, COLBK ← `$1F75` |
| 3 | `$1453` | 48 | HSCROL ← `$3008[0]`; HPOSP0-3 ← `$302F-$3032`; colours |
| 4 | `$14A7` | 72 | HSCROL ← `$3008[1]` |
| 5 | `$153F` | 88 | HSCROL ← `$3008[2]`; COLBK ← `$15B3` (in-game tail `$155F` → `JMP $14B6`, *verified* SYM §9) |
| 6 | `$14A7` | 104 | HSCROL ← `$3008[3]` |
| 7 | `$14A7` | 120 | HSCROL ← `$3008[4]` |
| 8 | `$1573` | 136 | HSCROL ← `$3008[5]`; COLBK/COLPF2 ← `$15B4` |
| 9 | `$14EB` | 152 | CHBASE ← `$20`; HSCROL ← `$3008[7]` = `$300F` (player 0) |
| 10 | `$1505` | 168 | CHBASE ← `$38`; COLPF2 ← `$1F70`, COLPF1 ← `$15B6` |
| 11 | `$14A7` | 184 | HSCROL ← `$3008[8]` (player 1) |
| 12 | `$1522` | 200 | CHBASE ← `$20`; COLPF2 ← `$15B5`, COLPF1 ← `$15B7` |

- Dispatch: VDSLST head `$13F0` → tables `$15B8/$15C6` (14 entries, all seeded); handler loads X = `$3002` (event index), shared tail `$14B6` does `INC $3002` then indexes with the pre-increment X (*verified*, SYM §5.2/§9 lead-reviewed wording).

### 3.3 Row ↔ object map and fine scroll

- Eight HSCROL row-pairs, counter `$3008+n`, offsets `$15D4+n` (*verified*, MOD 4c §2):

| rows | object | counter |
|---|---|---|
| 7-8 | target 0 / title row | 0 |
| 9-10 | target 1 / title row | 1 |
| 11-12 | target 2 / title row | 2 |
| 13-14 | background wave 0 | 3 |
| 15-16 | background wave 1 | 4 |
| 17-18 | background wave 2 | 5 |
| 21-22 | player 0 row | 7 (`$300F`) |
| 23-24 | player 1 row | 8 (`$3010`) |

Counter 6 (`$300E`) is never written by the DLI chain (*verified*, MOD 4c §2). Player-0 = `$300F` was FEAS's [H]; confirmed live by motion-correlation (changes only while the stick moves, silent at centre; *verified*, TRC §2 `play_move`/§4 item 6).
- Scroll helper `$1277` (*verified*, MOD 4c §1): counter wraps 0→3→0; on wrap the row's two 16-bit LMS pointers move ±1 byte (coarse step = 4 logical px = 8 physical); fine step = 1 logical px = 2 physical px via HSCROL. All four counter values observed live (*verified*).
- **HSCROL rendering rule** (*verified* live 2026-12-16 against real Altirra end frames, `lead_probe_out/title_anim_playcheck.py`): a mode-4 display-list row whose instruction has **bit 4 set** (`$54/$D4` rows 7-12 and 21-24) displays the source window starting at `8*LMS + 32 − 2*counter` px (ANTIC prefetches 4 glyph bytes = 32 px; HSCROL delays the display = content moves right by 2 px per counter unit). The fetch is **44 bytes**, not 40. Title rows 6-11 match the recorded end shot 15360/15360 px with this rule (the earlier "+2*counter" model scored 91.5% and the sign-only "−2*counter" 89.7%); play rows 20-23 (counter 0) match exactly at +32 px, so both scenes are affected. Mode-4 rows with bit 4 clear (rows 3-6) and the mode-2 rows (bit 4 clear) do not shift. This is why the title/play rows 6-11 and 20-23 were 25.6 NES px off before the 2026-12-16 fix; the decoder (`tools/analyse_display.py`) and `tools/atari_dlkit.py::mode4_pixel` now implement the rule (44-byte strip).
- Per-frame motion workload (*verified*, FEAS §2, 600 play frames): LMS changes on rows 7-8: 51, 9-10: 48, 11-12: 32, waves: 38 each, player 0: 140, player 1: 0 (inactive in that run).
- Spawn/despawn DL writes (*verified*, MOD 4c §6): spawn `$0C91` sets both LMS bytes to template+`$30`/`+`0` (direction bit 7) and resets the counter; natural despawn leaves the DL alone; explosion-path despawn (`$136D`, only caller `$0DEF`) restores the DL from template.
- Type-7 banner re-points the DL: `$054C-$054F := 44 E6 26 84` (mode-2 row 19/20 entries) and `$30A5 := $20`; at countdown end they revert to `42 96 26 82` (*verified*, MOD 4a §4/§5, MOD 4c §6; the window `$051F-$0562` is compared byte-exact against all goldens, 0 mismatches).

### 3.4 G1 evidence: 0.8× fit and measured workload

- G1 decision: 0.8× horizontal for gameplay art/sprites, fonts/text 1:1 into 256 px (*verified* decision, FEAS §6, PLN §3.1/D5). At 0.8× one fine scroll step = 1.6 NES px; floor mapping gives fine X 0,1,3,4 for counters 0-3 (*verified*, FEAS §2).
- Measured tile workload for G0 option A (*verified*, `display_variants.json` via AST §1 + `tools/count_display_variants.py`): **10,524 distinct moving-row 0.8× tiles** + 847 static = 11,277 observed, vs the 256-table / 512-per-8-KiB-CHR budgets → per-position tiling is infeasible; the pre-shifted-strip design (option A) is the measured plan. The script exits 1 on 36 documented capture-timing boundary mismatches (INIT/stall edges) — diagnostic count, not a pass/fail gate (AST lead-verification note).
- Per-frame display state for Stage 3: `docs/display_model_state.json` (21,910 frames: row table + per-row LMS pointers and fine counters; *verified*, MOD 4c §10).

### 3.5 Text rows and 1:1 fit (G1)

- Text lives on mode-2 rows; measured content per row (*verified*, TXT §2): rows 19/20 = block title letters (graphics codes `$C0-$CF` = inverse glyphs `$40-$4F`, runs of 9+4/9+5 glyphs); row 25 = HUD labels in the `$0580` window buffer (` SCORE `, ` TIME `, second ` SCORE `; line 1 carries `_` bars, `!!!!` ammo marks, `$99` boxes); row 26 chained from row 25 (DL opcode `$02`, no explicit LMS — continues row 25's pointer to `$05A8`, which runs past the captured window — digits **not captured**, open, §9).
- 32 NES columns vs 40 Atari columns: block-letter rows fit re-centred (max run 9); HUD label row spans cols 4-38 (35 cols) → **does not fit**; proposed split (row 25 ` SCORE nnnnnn  TIME nn`, row 26 `HIGH SCORE nnnnnn` + ammo marks) is a *proposal, not decision* (*hypothesis*, TXT §3).
- Glyph inventory: ≤ ~60 8×8 tiles needed; NES has no per-character inverse → bake inverse glyphs as separate tiles (*verified* inventory / *hypothesis* implementation note, TXT §4).
- HUD score/time digits and the second ` SCORE ` label sit in the `$0500` window; the trace `disp` window ended at `$05FF` — re-capture with a wider window is a Stage-3 item (*verified* open, AST §3.6, TXT §5.1).
- **ANTIC mode 4 is a five-colour character mode (verified live 2026-12-16):** screen-code bit 7 makes the 2-bit pixel pattern `11` use the fifth playfield colour PF3 = COLPF3 (`$D019`; the game never writes `$D019` — OS VBI loads it from COLOR shadow `$02C7` = `$00`, and live per-scanline reads show COLPF3=`$00` everywhere). Bit 7 does **not** complement the pixel bits and does **not** select a second glyph bank: the left (black) submarine is the inverse-coded form of the same boat art (`$B8-$C0` = glyphs `$38-$40` + bit 7; rows 20-21, cells cols 12-19), pixel-identical to the normal `$38-$40` player-boat art except every `$2A` gold pixel is `$00` black. Capture colours in the sub bbox `$00/$04/$24/$98` (no `$2A`); GRACTL=0 leaves the sub unchanged, so it is playfield (not PMG). Colour-register shadows `$02C0-$02C8` = `0C 0C 0E 0E 2E 0C C4 00 36` (COLPM0-3, COLPF0-3, COLBK) are restored by the OS VBI each frame; the game's DLI2 then sets COLPM0-3=`$2A` from `$1F6A`. Decoder: `tools/analyse_display.py` mode-4 map BK/PF0/PF1/PF2, or BK/PF0/PF1/PF3 when code bit 7 is set.

### 3.6 Palette fit (G4 evidence)

- Measured Atari→RGB→NES table and bands (*verified*, PAL §1-§2): `$36`→NES #18, `$38`→#17, `$3A`→#26, `$3C`→#3B, `$94`→#1C, `$96`→#11, `$98`→#11, `$00`→#0C, `$0C`/`$0E`→#0B; COLPM0-3 = `$2A` on every sampled boundary frame (sprite palette). **7 distinct NES colours** over the whole measured screen vs the 13 limit; static within runs — no per-frame palette writes needed (*verified*, PAL §2/§5, FEAS §2: tables constant on all 600 play + 300 title frames).
- 186 of 280 attribute cells contain an unresolved value (`$04`/`$24`/`$2A`) — conditional on those resolving into the blue/green family (medians suggest yes) (*verified* count, *hypothesis* resolution, PAL §1/§3). Resolution path: one Altirra probe (~10 min) before G4 sign-off (*verified* recommendation, PAL §1).
- Known merges: `$96`/`$98` both → #11 (water bands lose boundary; accept-and-document recommended); `$00` (HUD text) shares NES entry with `$94` but never co-occurs in a cell; `$0C`/`$0E` not separable, harmless (*verified*, PAL §3).
- Cells straddling DLI band boundaries ({3,4} and {5,6}) carry up to 4 colours — at the per-cell limit, no raster palette writes needed, consistent with G0 option A (*verified*, PAL §3).

### 3.7 PMG objects, collision hardware, latch

- PMG: PMBASE `$30`; four player-glyph sources `$0945/$094D/$0955/$095D` copied to cells `$341C/$351C/$3620/$3720`; missiles M0-M3 at `$3300-$33FF`; GRACTL `$03` (*verified*, SYM §11.7/§4, AST §1). PMG shape memory `$3300-$37FF` was captured per-frame (`pmgmem` region) and the per-cell write timelines reconstructed (*verified*, TRC §1, AST §1 `pmg_live_observations.json`).
- Shot ↔ PMG mapping (*verified*, MOD 4b §2): P0 shots (slots 0-3, `$302B-$302E`) → HPOSM0-3 (`$D004-$D007`, write loop `$0A2C`); P1 shots (slots 4-7, `$302F-$3032`) → HPOSP0-3 via DLI band 4 (`$1462`, `$D017` VCOUNT trigger); boat (`$303B-$303E`) → HPOSP0-3 every VBI (`$0994`). 8 shot slots multiplexed onto 4 missiles (*verified* counts; the multiplexing itself is [H]-inferred, PAL §4 note).
- GTIA readback semantics (*verified*, Altirra Hardware Ref. via MOD 4b §2): `$D000-$D003` write HPOSP0-3 / read M0PF-M3PF; `$D004-$D007` write HPOSM0-3 / read P0PF-P3PF; `$D01E` = HITCLR. The game copies `$D000-$D007` → `$3095-$309C` (`$09B8`) then writes HITCLR (`$09C3`), so the scan acts on the *previous* displayed frame's collisions.
- Collision scan (`$0CC7-$0D76`): X = 7…0; skip `latch[X]==0`; `v = $3013[X]+4` (previous-frame shot life + 4); skip if `v >= $9E`; bucket Y = largest index with `v >= $1F5A[Y]` using **`$1F5A[0..5]` = `40 50 60 70 80 90`** (`LDY #$05`, verified in DIS `$0CDE-$0CE8`; the `$A0` at index 6 is unused data — STA §5.3 lists it as a 7th table value, superseded); `Y<3` → hit a target slot Y (skip if already exploding), `Y>=3` → playfield-explosion record path requiring `latch[X] & $08` (*verified*, MOD 4b §5; hit geometry is row-band-based, shot X irrelevant — *verified* live, STA §5.3).
- Collision-latch shadow `$3095-$309C`: on hit frames exactly one byte (`$3095+consumed-slot`) flips `00 → non-zero` for one frame; pairing with the consumed slot held for **44/44** two-player hits (`$01/$02/$03/$04` values, slots 0-7 both players) (*verified*, TRC §8.2); **the source of the non-zero GTIA read is unresolved** — Altirra's `$D000` readback returns `$00` in normal frames, CPU watchpoints caught no writer; non-hit flips also occur (*hypothesis*, STA §4/§5.4, TRC §3-§4 item 9). The observable one-shot contract is what the validators assert.
- Sprite budget: worst case 4 players + 4 missiles = **8 sprites/line = the NES limit, zero margin** (*verified*, PAL §4); explosions must stay BG tiles / in-object shape swaps (the starburst is a target-cell glyph swap via `$12E3`, not a 9th sprite — *verified* presence, STA §5.5). Missile vertical positions were never captured (PMG VPOS unsampled) — missile-lane placement remains a design input (*verified* absence, AST §3.3).

## 4. Game flow (mode, INIT, timer, round end)

- **Mode flag `$04C6`**: 1 = attract/title, 0 = play (*verified*, SYM §5.1). Write sites: `$0602` (INIT_ATTRACT→1), `$0619` (INIT_GAME→0), `$0864` (foreground START→0), `$09E2` (VBI START press→0), `$1121` (bonus continuation, no-op value), `$1128` (expiry return→1) (*verified*, MOD 4d §2). Live: 1 after boot, 0 after START (*verified*, SYM §12).
- **Console keys** (`$D01F`, active low; bits 0=START, 1=SELECT, 2=OPTION): START polled in VBI (`$09D6`), SELECT/OPTION in foreground (`$0812`/`$0833`) (*verified*, SYM §3-§4). SELECT toggle 3-frame latency, OPTION 3-frame latency, no extra toggles while held (release-wait loops `$0824-$082E`/`$0845-$084F`) (*verified*, STA §0, TRC §2). The keyboard/console scanning itself is an Atari-OS service (task brief cites `$E80E-$E81C` in OS ROM; not re-derived here — outside the image window) — *hypothesis*/reference only; the game consumes nothing but `$D01F` bits 0-2 (*verified*, SYM §3: keyboard otherwise unused; `$02FC` latch is the hold mechanism).
- **Console-hold VBI exit**: while `$02FC == $0A` the VBI mutes POKEY, zeroes `$3012` and exits — spawn/timer/round-end/HUD/rank are all skipped; the timeout countdown at `$099D` runs *before* both exits, so it counts on every frame (*verified*, MOD 4d §2). This is the mechanism behind the "stalled" trace frames.
- **START press**: VBI bumps `$3001`, sets `$04C6=0`, exits XITVBV; foreground consumes `$3001` at `$0854` → `$085C` → `INIT_GAME $0612` next frame (*verified*, MOD 4d §2-§3). A second START *during* play restarts the round (scores cleared, `$3087` back to `$99`, `$30A6`/flags/threshold reset; never returns to attract) — *verified* live (TRC §8.3). **Holding START re-runs the whole init every frame** (`$3001` is only zeroed inside INIT_SHARED at `$077E`) — *verified* (TRC §8.1/§8.3).
- **INIT chain** (*verified*, MOD 4d §3): `INIT_ATTRACT $0600` (`$04C6=1`, timeout `$8F00`) and `INIT_GAME $0612` (`$3000=0`, `$04C6=0`, scores `$04C0-$04C5=0`, timeout 0) both fall into `INIT_SHARED $0628-$0787`: POKEY mute; `$3000-$30FF` + `$0580-$05FF` clears; `$02C0-$02C8` colour preset; `$04CB=$0F`; `$30A8=$30A9=$01`; `$26BE-$26E5` (message rows) clear; boat X from `$0941-$0944`; `$308D=$60`, `$308E=$A0`; `$307B=$9F`; `$3087=$99` (`$076A`); `$022F/$0230/$0231/ $D01D/$D20F/$026F` presets; VVBLKD install; `INC $3000`; `$3001=0`; `$02FC=$FF`. INIT does **not** touch `$04C7`, `$04CE`, best score `$04C8-$04CA` or the `$CA-$CD` pointers (*verified*).
- **Timer** (*verified*, MOD 4d §4, TRC §8.1): `$3087` BCD seconds (init `$99`), displayed via `$0FE5/$0FE7`; `$3088` frame divider 0-59, INC'd every full play VBI (`$1022` gates on `$04C6==0`); at `$3C` wrap: `$3088=0`, BCD-decrement `$3087`, and `INC $3089` in the same frame. `$3089` is a **write-only counter of play-seconds since the last INIT** (sole reference `$1041` whole-image; sole clear = INIT block clear) — the old "elapsed-seconds" and "$63/$81 anomaly" readings are resolved: `$63`/`$81` = 99/129 play-seconds, reproduced (*verified*, TRC §8.1-§8.2). Absolute first-increment frame is boot-phase dependent; the invariant is "first increment + 60k".
- **Round end at expiry** (`$3087` reaches `$00` in mode 0; decision and expiry are the same VBI) (*verified*, MOD 4d §5, TRC §8.1-§8.2). Code order, all measured in one frame:
  1. Best-score copy (`$1056-$1083`): X=1 then X=0, whole-triple lexicographic compare (`$04C0+X,$04C2+X,$04C4+X` vs `$04CA,$04C9,$04C8`), copy when greater; both players scanned regardless of `$04C7`. Observed result equals pairwise byte-wise max in all samples.
  2. `INC $30A6` (`$1089`) — rounds-expired counter.
  3. Threshold re-arm (`$1092-$10AE`): `$30AE=$05,$30AF=$00` then BCD-add `$45` × `$30A6` → ladder **BCD(5 + 45×`$30A6`)**: level 1 → 50, level 2 → 95 (re-arm replaces; the bonus branch adds).
  4. Qualification flags (`$10B0-$10CC`, X=1 then X=0): clear then set when `score[$04C0+X] > $30AF`, or equal and `score[$04C2+X] >= $30AE`.
  5. Attract-timeout re-arm `$8F00` (`$10CF-$10D6`) **before** the branch.
  6. Branch on `$30A8|$30A9`: **bonus** (`$10E1-$1124`): timeout zeroed, threshold += BCD `$45`, message row `$26C6` := `NEXT BONUS TIME AT ` (19 chars, `$11F1`) + new threshold digits, `$3087 = $30` (30 s), mode stays 0. **No bonus** (`$1126-$1128`): `$04C6 = 1` (attract), timeout counts down again.
  - Live confirmations: first expiry 1-player no-score → return at frame ~5943/5944 (phase ±1); two-player bonus at f5971 (P0 63 ≥ 50 → flag; message `NEXT BONUS TIME AT 009500 `, timer `$30`), second expiry f7771 (81 < 95 → return, best `00/129/00`, title row `008100`); bonus interval exactly 1,800 frames = 30×60 (*verified*, TRC §8.2, MOD 4d §5/§9).
- **Results block** (`$112C-$1180`): while `$30A6 != 0` the round-over phase clears per-player shot-X bytes/registers by qualification flag and runs the label loop; `$302B-$302E == 0` in **every** golden frame carrying the condition (108 frames, 0 violations) (*verified*, MOD 4c §7, MOD 4d §5.7).
- **Attract timeout `$04CC/$04CD`**: init `$8F00` (`$0607-$060C`); VBI decrement with borrow (`$099D-$09AD`) on every frame including held-console frames; foreground restarts when the high byte `$04CD ∈ $01-$7F` (`$07A8-$07B7`) via `JMP ($000A)` = `$0600` (*verified*, SYM §5.1). Measured re-init at recorded frame 3,554; window first opens after ≈3,841 decrements ≈ 64 s NTSC — this **refines** the earlier "~4096 frames ≈ 68 s" figure (*verified*, TRC §2/§4.3). Attract check cadence ≈ once per 3-frame foreground iteration; the single observed entry fits check phase ≡ 2 (mod 3) (calibrated against one event, *verified-with-caveat*, MOD 4d §6/§10).
- **Title page** (*verified*, MOD 4d §7): boot screen **is** the high-score/rank page (STA §1 scenario 1, visual). Rank row `$2EB8-$2EBF` written every **full** VBI by `$1009-$1021` from table `$1204` ("ADMIRAL ENSIGN  !!!!"), screen code = chr−`$20`; decoded `ADMIRAL ` (`$04CE=0`) or `ENSIGN  ` (`$04CE=1`). HIGH SCORE row `$2ED6-$2EDD` by `$0FF5-$1006` via `$1358` printing `$04CA,$04C9,$04C8` — lags a best-score change by one frame (HUD runs before round-end in the VBI). Message row `$26C6-$26DF` written only by the bonus branch, persists through attract, cleared by the next INIT_SHARED (`$0672-$067A`).
- **Rank re-point question — closed**: there is **no delayed re-point writer**. In `title_option` `$04CE` flips at f63-64; the rank row stays ADMIRAL until **f85** because f62-f84 are console-hold VBI exits that skip the rank render; f85 is the first full VBI after the f84 release (*verified*, MOD 4d §7, TRC §10; the "$307B scroll-phase" path is ruled out — `$307B` stays `$9F`, `$CA-$CD` stay `$0000` in attract).
- **Two-player aspects** (*verified*, MOD 4d §8): scores/thresholds/flags are per-player and independent of `$04C7`; round-end evaluates both players; `$04C7` selects the *live* player for fire, movement and HUD score rows (`$0FA6-$0FCB`, one row at `$04C7=0`, two at `1`); hit→score attribution uses the **consumed shot's slot** (`slot >> 2`), not `$04C7`. Scores persist into attract and are cleared by the next START (*verified*, STA §7.3/§9.4 correcting the vacuous first-half check).

## 5. Input

- **Joystick/stick**: STICK0 shadow `$0278`, STICK1 `$0279` (OS-filled); fire STRIG0 `$0284`, STRIG1 `$0285` (*verified*, SYM §3). Movement loop indexes Y by `$04C7` (`$0E02-$0E05`); with `$04C7=1` it runs Y=1 (port 1) then Y=0; fire loop scans triggers X=1 then X=0 (*verified*, STA §2.1 [V-stat `$0E02-$0E06`, `$0E48-$0EAB`]).
- **Direction semantics** (*verified*, DIS `$0E06-$0E3E` + live): left move possible when **bit 2 (`$04`) is clear**, right when **bit 3 (`$08`) is clear** (active low); right test runs after left so it wins ties; step 1 unit/frame; clamps **`$37`=55** (left) / **`$C8`=200** (right), reached in 41/145 steps from the `$60` start; centred `$0278` = `$0F`; 1-frame press→X latency (STA §0, TRC §2 `play_move`). Fire reads `$0284+X != 0` → button up (*verified*, MOD 4b §3). Note: the validators' stick constants (centre `$0C`, left `$08`, right `$04`, MOD 4c §9) are a normalised encoding — behaviourally identical for the game's `$04/$08` masks; do not copy the constants verbatim, copy the masks (see §9.2).
- **Only left/right and fire exist**; no up/down, no keyboard, no other input is read in play (*verified*, SYM §3/§5, STA §0).
- **Console keys**: START/SELECT/OPTION on `$D01F` bits 0-2 as in §4. The harness drives them via AltirraBridge `a.consol()`; the OS-level scan routine is outside the image (§4).
- **G2 — proposed NES mapping (D14, PLN §1/§5): this spec's recommendation.**

  | NES control | Atari function | Rationale |
  |---|---|---|
  | A (pad 1/2) | fire | primary action on the conventional button; both pads need fire (two-player scenarios fire on both ports, *verified* TRC §2 `p2_fire`) |
  | B | OPTION / level (ADMIRAL↔ENSIGN) | the only auxiliary function; NES has no OPTION key |
  | START | START (enter play / restart round) | direct |
  | SELECT | last-player select (0/1 toggle) | direct |
  | D-pad left/right | boat movement | the only axes the game reads |
  | controller 2 | player 1 | original supports simultaneous two-player fire on ports 0+1 |
  | D-pad up/down | — | unused in the original |

Recommendation: **confirm D14 as proposed** (it matches the original's exact input set: {left, right, fire} × 2 ports + 3 console keys, *verified* above). Alternatives considered and not recommended: swapping A/B puts the primary action off the conventional button; folding OPTION into START+SELECT loses one-key toggling the original's release-wait UX depends on (*hypothesis* on UX feel; the key-count fact is *verified*). Console keys necessarily live on controller 1 — player 2 has no menu access, same as the original's shared console.

## 6. Objects and rules

### 6.1 Targets (3 slots)

- State block `$3045-$3062`, stride-3 per slot s=0..2 (*verified*, MOD 4a §4): `$3045+s` occ (0/1), `$3048+s` type, `$304B+s` aux (move-phase counter), `$304E+s` e4e = TYPE_DELAY[type] (table `$15DD` = `00 01 01 01 01 00 00 01`), `$3051+s` dir (`$01`/`$FF`, 0 when hit/empty; table `$15E7` = `00 FF 01 FF 01 FF 01 01`), `$3054+s` ctr (move-frame counter), `$3057+s` explosion timer (**not cleared by spawn — residuals persist**, *verified* per-field).
- Types: 1-7 live; 8/9/`$A` explosion states; `$B` triggers despawn and is never observed persisting (transient in-VBI, *verified*-live-never-observed + [H] mechanism, STA §4/§5.5). Entering `$B` → despawn via `$136D` (*verified*, MOD 4a §4 step 6).
- Spawns: at most one per VBI, slot order 2→1→0, RNG-gated (§8); spawn init `$0C5F-$0C8E` sets occ/type/e4e/aux=0/ctr=0/dir (*verified*, MOD 4a §4).
- **Cadence gate `$0B19-$0B33` does NOT gate spawning**: on gate failure the code `JMP $0C00` straight into the spawn attempts; the gate only selects the `$0B36-$0BFB` presentation block (row-scroll updates, `$307A` toggle, `$307B` demo-scroll phase, `$30B0/$30B1`, `$CA-$CD` pointers). Gate tests `($14 & 3) | $04C6` (ADMIRAL) or `($14 & 7) | $04C6` (ENSIGN) (*verified*, MOD 4a §2 — this corrects the earlier "`$14`-throttled spawn" reading and PORTING_PLAN §2.3).
- **Attract spawns demo targets** through the same system (33 spawns in the 4,400-frame `attract_timeout`; demo targets alive at record frame 0) — *verified*, MOD 4a §2, correcting PORTING_PLAN §2.3 / STA §2.4's original wording (STA §2.4 carries the inline correction).
- Presentation cadence is strict on the recorded-frame grid: gate-pass frames ≡ 2 (mod 4) in every scenario that has them (ADMIRAL period 4); the ENSIGN `& 7` variant is **never exercised live** (*verified*-stat only, MOD 4a §2, open §9).
- Lifetimes (*verified*, MOD 4a §4, byte-exact in goldens): un-hit e4e=1 (types 1/2/3/4/7) → **384 frames**; e4e=0 (types 5/6, move every frame) → **192 frames**; natural despawn at ctr ≥ `$C0`. Hit targets: type 8 at hit frame (timer samples 7 same VBI), 9 at **+7**, `$A` at **+15**, despawn at **+23** (*verified*, STA §5.5, TRC §2 play_fire, MOD 4a §4 — 48 injected hits, zero mismatches). Starburst visible at states 08 and 09; what 0A draws is *hypothesis* (STA §5.5).
- **Type-7 special target** (*verified*, MOD 4a §5): only slot 1 (X==1 reaches the S3 path); normal path rejects type 7 everywhere. Conditions: S1 pass, S3 bit 7 set, and `($3087 & 3)==0`; type forced 7, no S2 read; direction from S4. `$3087` is BCD seconds → in play the gate opens when seconds ≡ 0 (mod 4); in attract `$3087` is pinned `$99` (&3=1) so type 7 is impossible until a natural expiry zeroes `$3087`. On spawn in play mode: `$30A5 := $20` + banner DL writes (§3.3); `$30A5` counts 32→0 (`$0A0C-$0A18`) then restores. Observed spawns: play_fire f361, round_idle f1151/f3596/f4200, bonus f1318/f3693/f6120 — all slot 1, all with (`$3087`prev)&3==0, `$30A5=$20` on the spawn frame (*verified*-live). Presence tone on ch4 while alive (§7, SND E5).
- Boot-time target state before trace frame 0 is not modelled (models seed from frame 0) — *verified* scope exclusion; open item §9.

### 6.2 Shots, ammo, reload

- 8 shot slots: life `$3023-$302A`, X `$302B-$3032`; life shadow `$3013-$301A` (one-frame-delayed copy `$3023-$3027`, written `$0A8C` block) (*verified*, MOD 4b §1/§9, MOD 4c §11).
- Slot ↔ player: `slot = $1F8F[(player<<2)+ammo]`, `$1F8F` identity over 0-7 → P0 slots 0-3, P1 slots 4-7 (*verified*, MOD 4b §1).
- Fire path `$0E40-$0EAB` (*verified*, MOD 4b §3): play-mode only; per player X: skip if `$30A8+X==0` (not qualified), `$3043+X!=0` (cooldown, DEC), `$303F+X!=0` (reload lock, DEC), or `$0284+X!=0` (button up); else set cooldown `$20`, `ammo := (ammo-1)&3`, on ammo wrap set reload lock `$98` (152) **same frame as the 4th shot**, write shot X = player X, life `$AC`, `$3084 := $1F`. (`$3093+X := 1` scratch never read.)
- Cadence (*verified*, STA §2.2, TRC §2 `play_fire`): shots at frames 1/34/67/100 within a magazine (interval 33 = cooldown `$20` + 1 check frame); `$3041` sequence `03,02,01,00`; after the 4th shot the 152-frame lock gives the observed 185-frame gap (f112→f297 = 32+152+1); auto-refire while held (new magazine at f285 = lock frame + `$20` + `$98`); after release the gun is ready 7 frames later, re-press fires 1 frame after that.
- Decay `$0EAD-$0EE7` (*verified*, MOD 4b §4): `life -= 2`; stop at ≥ `$90`; parity `+$14&1` wobble; below `$40` the shot dies (life and X cleared together). Live: slot life starts `$AC`, ~66-70 frames alive (STA §2.2 [V-live timeline]).
- **RELOAD label** (*verified*, TRC §2 `play_fire`): screen codes `32 25 2C 2F 21 24` ("RELOAD") live at **`$05B4-$05B9`** (P0 window; P1 window `$05C1-$05C6` is *[H]*), present exactly on lock frames (`$303F != 0`) — P1 window [H-cont.]; write path `$1181-$11BC` (two-pass loop, table `$1214`, `Y=$25` while locked, else ammo-indexed); the DL row that renders it on screen is still *[H]* (candidates: low-memory LMS row; all 16 scrolling rows point at `$27xx-$2Cxx`). The "RELOAD string at `$1233` has no code reference" recon claim is superseded (display path now traced; the string-table claim itself retracted where it implied no label exists — TRC §2, PLN §2.3 wording).
- Shot shadow non-zero values `04/08` appear both on hit frames and non-hit frames (`$08` = the bit-3 "candidate" the record path tests) (*verified* observation, TRC §2/§3).
- Round-over phase clears P0 shot-X + `$D004-$D007` while `$30A6!=0, $30A8==0` and P1's analogously (*verified*, MOD 4c §7).

### 6.3 Explosion records and blit

- Record path (bucket Y ≥ 3) writes, **indexed by shot slot** (*verified*, MOD 4a §8 correcting STA §9.6's Y=3-5 window reading): `$305A+slot`/`$3062+slot` = `$051F/$0520 + $15D4[Y]` + `((shotX-$20)>>2)` 16-bit add; `$306A+slot = Y`; `$3072+slot = $10`; `$30AC` holds the slot (`$0CFF STY` / `$0D02 LDY`). Blit `$0D7E-$0DC3` + `$12E3`: two calls/frame (`±$28` row step by Y), decrement `$3072+slot`, clear `$305A/$3062+slot` at 0 → record lives **8 frames** (*verified*, MOD 4b §7; `$3072=$0E` on write frame, cleared 8 later, [V-live]).

### 6.4 Collision bookkeeping, scoring, two-player

- Hit effect on target slot Y (*verified*, MOD 4b §6): timer `$3057+Y := 8`, dir `$3051+Y := 0`, then type `$3048+Y := 8`; the same-VBI explosion-timer decrement makes the live timer read 7 on the hit frame (*verified*, golden).
- Score add (*verified*, MOD 4b §6, STA §5.2): BCD `SCORE_TABLE[type]` — `$11D5` = `00 01 01 03 03 05 05 10` indexed by the **pre-hit** type byte — added to `$04C2+(slot>>2)` with SED carry into `$04C0+(slot>>2)` (carry sets only when the result exceeds `$99`). Verified live: type `03`/`04` both add BCD `03`; `$04C2 $00→$03→$06` across two hits.
- Consumption of the hit shot: `$302B+X := 0`, `$3023+X := 0`, `$D004+X := 0`; `$3085 := $20` (*verified*, MOD 4b §5-§6).
- Score layout (*verified*, SYM §5.1, STA §5.2/§7): BCD, interleaved — P0 `$04C0/$04C2/$04C4`, P1 `$04C1/$04C3/$04C5`; HUD prints `[C0][C2][C4]` (one value-3 hit shows "000300"); the ×100 scale of the middle pair is a **display convention, not traced to a multiply** (*hypothesis*, STA §4). Best score `$04C8-C$04CA` byte order lo/mid/hi mirrored from the playing triple; best displays as CA,C9,C8 (STA §7.1 corrects the earlier "`$04C8`=points" guess).
- Two-player specifics (*verified*, TRC §2 `p2_fire`, MOD 4d §8): P1 shots use slots 4-7 (`$3042` ammo, `$3040` lock), same cadence; scores interleave per player byte-pair; both ports can fire simultaneously; round-end evaluates both players regardless of `$04C7`; best-score copy scans X=1 then X=0.

### 6.5 Boats, drift, HUD

- Boat X `$303B-$303E` (surface unit): init `$40/$48/$C0/$C8` from `$0941-$0944` (image bytes verified); drift once per 256 frames when `$14 & $FF == 0`: INC `$303B/$303C`, DEC `$303D/$303E` (*verified*, SYM §5.2, STA §0 — events at f198/f454/f487 etc., 23 consecutive exactly-256-frame intervals, zero slip, TRC/MOD 4a §3).
- Player boats `$308D/$308E`: init `$60`/`$A0` (96/160) at `$06BC/$06C3`; movement/clamps in §5.
- HUD score rows: `$0FA6-$0FCB` via `$11D3` bases `$05AB`/`$05C7`; X runs `$04C7`..0 (one row for single player, two for two-player) (*verified*, MOD 4d §8). Timer display `$05BC`/`$0FE5-$0FE7` renders `$3087` (*verified*, SYM §5.2, MOD 4d §1).

## 7. Sound

Live-inventory summary (full detail: SND; state machine: MOD 4e). Channel ownership is exclusive
per mode — **no two writers target the same channel in the same mode** (*verified*, SND §2).

| Effect | Channel | Trigger | Behaviour |
|---|---|---|---|
| E1 title tune | all 4 | attract only (`$0798` mode test; play never calls `$086A`) | 4 voices from 32-entry pitch tables `$08C1/$08E1/$0901/$0921`, X = `$30B2 >> 2`; AUDC `$A6/$A4/$A4` + ch4 cycle `($30B2&7) EOR $A7`; step one per **3 frames**; 128-active/128-silent (`BPL`) blocks = 384 frames each (live boundaries f95/f479/f863) (*verified*, SND E1; 333/333 captured steps match `music_writes()` byte-for-byte) |
| E2 shot SFX | ch1 | fire, `$3084 := $1F` (`$0E9B`, play-only) | envelope on **odd-`$14` frames**: DEC then index tables by the **pre-decrement** counter: AUDC1 ← `$1EC2[X]` (vol 8→0), AUDF1 ← `$1EA2[X]` (divider `$06→$00` — pitch rises); AUDC written **before** AUDF on ch1; 31 writes/shot (~62 frames) (*verified*, SND E2; 267/267, 573/573 table matches) |
| E3 boom SFX | ch2 | hit/record, `$3085 := $20` (`$0D75`) | same odd-`$14` block: DEC, AUDF2 ← `$1F02[X]` (`$40→$5F`, pitch falls), then AUDC2 ← `$1EE2[X]` (vol 15→0); 32 writes (~64 frames). **Index-32 edge**: the first write indexes counter `$20`, one past the 32-byte tables — AUDF2 reads `$1F02[32]` = `$1F22[0]` (`$22`), AUDC2 reads `$1EE2[32]` = `$1F02[0]` (`$40`); the tables are contiguous, so the overflow reads the neighbour's first byte. A real quirk of the original (envelope indexed 32→1), reproduced exactly, not "corrected" (*verified*, SND E3: 92/92, 369/369) |
| E4 type-5/6 presence | ch3 | play VBI scan `$304A/$3049/$3048` for type 5/6 | AUDF3 ← `$2C` fixed; AUDC3 ← `$1F22[$14 & $0F]` = `22 22 23 24 25 24 23 22`×2 (poly `001`, vol 2-5); none present → AUDC3 ← 0 (*verified*, SND E4) |
| E5 type-7 presence | ch4 | play VBI, slot-1 type == 7 | AUDF4 ← `$60`; AUDC4 ← `$1F32[($14>>2) & $0F]` = `A6 A6 A5 A5 A4 A4 A3 A3 A2 A2 A2 A2 A1 A1 A1 A1` (steps once per 4 frames); else mute (*verified*, SND E5) |
| E6 control mutes | — | INIT / console-hold / attract | INIT: AUDCTL←`$00`, AUDC1-4←`$00`, `$D20F←$03`; hold-exit (`$09E8-$09FD`): AUDC1-4←`$00` every VBI + `$3012←0`; attract foreground clears `$3084/$3085` every iteration (*verified*, SND E6, 40/40 held frames) |

- **SFX index correction** (*verified*, SND §3): the 4e model indexed the envelope tables post-decrement; the live capture proves **pre-decrement** (`DEC $3084; TAX` where A was loaded before the DEC — DIS `$0EE9-$0F16`). RAM state (`$3084/$3085`) is unaffected; 4e's 100% RAM validation stands. Post-dec agreement would be 0% on boom writes; pre-dec is 100%. Port rule: index `table[counter]`, **then** decrement.
- AUDC layout (*verified*, SND §0, Mapping the Atari / Altirra HW ref; **corrected 2026-12-16** from the captured AUDC bytes + hardware decode): bits 7-5 = distortion/poly selector, bit 4 = volume-only (never written by the game), bits 3-0 = volume. `$A0|vol` (distortion `101`) = **no poly = pure tone** — title voices 1-4 (`$A6/$A4/$A4/$A0|vol`) and the ch4 special; `$22..$25` (`001`) = 5-bit-poly buzz (ch3, noise clock `63920/($2C+1)` = 1420 Hz); `$00..$0F` (`000`) = **5-bit+17-bit poly = noise** — ch1 shot and ch2 boom are **noise sweeps, not square waves** (the old "000 = undistorted divider/square" line was wrong). Title voice 4 is the **bass** (AUDF `$90-$FF` → 125-220 Hz, volume cycle `$A7..$A0`). In the captures the `$14`-indexed ch3/ch4 patterns run with `$14 = frame + 58 (mod 64)`; the SFX tables index the **pre-decrement** counter. Full corrected decode, the 2A03 rewrite and its residuals: **docs/STAGE6_SOUND.md**.
- AUDCTL written `$00` once at INIT (`$062D`), never again → `$D20A` stays 17-bit-poly mode all session (*verified*, MOD 4a §7, SND §0). `$D20F = $03` at INIT (`$0760`) (*verified*).
- The `$3084/$3085` decrement parity is per-scenario (external `$14` phase); every observation agrees with one phase per scenario (*verified*, MOD 4e §3, SND §4).
- **2A03 mapping** (implemented 2026-12-16; rewrite + residuals: **docs/STAGE6_SOUND.md**): attract = triangle (voice 1), pulses 1/2 (voices 2/3), pitched short-LFSR **noise** (voice 4 bass, approximate); play = **noise** carrying ch2 boom > ch1 shot > ch3 buzz, pulse 1 = ch4 special (exact volume fade). Conversion: pure tone `f = 63920/(2·(AUDF+1))`, noise rate `63920/(AUDF+1)`, pulse `P = (7·(AUDF+1)+1)/2 − 1`, triangle `T = (7·(AUDF+1)+2)/4 − 1`; noise index by nearest 2A03 period. The old "title v4 overcapacity/dropped" and "ch1/ch2 → pulse" notes are superseded. Live-schedule totals (old report-only predictions): `$D200` 3,554 / `$D201` 4,722 / `$D202` 3,077 / `$D203` 4,245 / `$D204` 7,156 / `$D205` 18,273 / `$D206` 3,354 / `$D207` 18,273 across the goldens (SND; MOD 4e §7).

## 8. RNG (POKEY `$D20A`) and the G3 decision

- **Exactly four `LDA $D20A` sites** in the whole image (*verified*, MOD 4a §1, whole-image byte scan `AD 0A D2`):

| # | addr | role | test | odds |
|---|---|---|---|---|
| S1 | `$0C0F` | spawn gate, per empty slot | `CMP #$FC`/`BCS` | pass iff ≥ `$FC` → **1/64** |
| S2 | `$0C1D` | type choice (+ slot-1 fallback) | `AND #$07`, reject 0 and 7 | accept **3/4**, then uniform 1..6 |
| S3 | `$0C30` | special slot-1 test (X==1 only) | `BPL` | bit7 **1/2**; on set + (`$3087`&3)==0 → type 7, no S2 |
| S4 | `$0C87` | type-7 direction sign | `BPL` | bit7 **1/2** (set → dir `$FF`) |

- Read consumption per attempt and the compound per-slot odds (slots 0/2 = 3/256 ≈ 1.17%; slot 1 = 1/128 at g=¼) are tabulated in MOD 4a §1 (*verified* derivation; golden spawn/attempt ratios 0.0021-0.0181 land in the predicted band, *verified*-live, MOD 4a §6).
- Golden totals (22,071 frames): **19,368 reads** = 19,131 S1 + 176 S2 + 54 S3 + 7 S4 → **183 spawns** (types 1-6 normal; type 7 seven times, all slot 1) and 48 collision hits (*verified*, MOD 4a §6/§10). The exact `$D20A` bytes are unrecoverable from traces (register not captured) — decisions are validated structurally (*verified* scope note, MOD 4a §6).
- POKEY facts (*verified*, MOD 4a §7, Altirra Hardware Ref.): `$D20A` = top 8 bits of a 17-bit LFSR (polynomial `1 + x^12 + x^17`, AUDCTL bit 7 = 0 all session); the register shifts one bit per machine cycle, so the byte stream depends on total cycle count — cycle-exact reproduction would require emulating the whole machine, and is **not required** (G3).
- **G3 decided (user, 2026-12-15): an equivalent software generator on the NES that preserves the call-site odds is accepted; no POKEY LFSR exactness** (*verified* decision, MOD 4a §9, HANDOFF). What the port must preserve (*verified* requirement list, MOD 4a §9):
  1. the four call-site semantics and read-consumption order (S1-S4, §1 table);
  2. gate 1/64 per empty slot per VBI; type uniform 1..6 with 25% rejection (reject 0 and 7); special/sign bits 50/50; slot-1 halving; at most one spawn per VBI; slot order 2→1→0;
  3. seedable/resettable per round (the original is deterministic per fresh boot; one boot ⇒ one fixed sequence — the port's exact sequence need not match, only the distribution);
  4. keep the call-site structure so bit-level comparisons stay possible. The LFSR reference (`tools/rng_model.py Pokey17Lfsr`, assumptions A1-A3) stays for research use only.

## 9. Consolidated open-questions / hypothesis ledger

### 9.1 Still open (*hypothesis* or unresolved — what's missing and what closes it)

Every item below is an open *hypothesis*-grade question; sub-claims inside an item are tagged
where they are *verified*.

| # | Item | Missing evidence → closing milestone |
|---|---|---|
| O1 | `$3095-$309C` non-zero read **source** (pairing is solid, 44/44; source unknown — Altirra readback returns `$00` in normal frames; non-hit flips exist) | GTIA readback experiment / breakpoints in Altirra → optional; the NES port replaces hardware collisions with software derived from the same shapes (MOD 4b lead note), so this is documentation-grade, not blocking (STA §4, TRC §4-9) |
| O2 | `$15E4-$1997` dense-data identity (+ sparse `$0433-$0505`, trailing `$1AB5-$1FFF`) | content-identification pass → Stage 3 asset work if the renderer ever needs it (SYM §13 Q9) |
| O3 | `$2D26` second-copy destination register at `$070D` (source mostly zero, low risk) | targeted probe → low priority (SYM §13 Q13) |
| O4 | `$022F` (SDMCTL) `$3E`→`$00` transition effect | Altirra ANTIC experiment → low impact (SYM §13 Q2) |
| O5 | `$4E/$4F` palette-mask values/provenance (never written in reachable code; mixed tables observed **identical** to sources ⇒ identity masks in effect) | writer probe; consumer side already known (DLI reads `$15B2/$15B3/$15B5-$15B7`, TRC §1) → treat as pass-through (*hypothesis*) unless a probe says otherwise (SYM §13 Q3, MOD 4c §11) |
| O6 | `$0222` = `$C00C` value/meaning (VVBLKI per docs, never written by the game) | Altirra OS docs / probe → low priority (SYM §13 Q12) |
| O7 | `$05C7-$05CE` zeroing writer (image bytes `80 90 90 90 90 90 90 80`) | writer watchpoint → low priority (SYM §13 Q7) |
| O8 | `$0E/$0F` + `$3BFF` purpose (legacy-blob writes only) | none expected; dead legacy → close by decision (SYM §13 Q4) |
| O9 | ENSIGN (`& 7`) spawn/presentation cadence never exercised live (no in-play OPTION press in any golden) | add an OPTION-during-play trace scenario → cheap (MOD 4a §2/§10) |
| O10 | Three GTIA values `$04/$24/$2A` unresolved to RGB (186/280 attribute cells conditional on them) | one Altirra COLPF/COLPM probe (~10 min) → **before G4 sign-off** (PAL §1, AST §3.7) |
| O11 | Missile vertical positions never captured (PMG VPOS readback returns `$00` in Altirra for this setup) | PMG VPOS sampling or NES-side design decision → Stage 3 display work (AST §3.3, TRC §3) |
| O12 | HUD row-26 digits / score-digit glyphs beyond the `$05FF` trace window | wider `disp` capture or derive from the `$0580` buffer model → Stage 3 (AST §3.6, TXT §5.1) |
| O13 | PMG page control bytes (`$3400/$3500/$3600/$3700` +0..3 = `80 80 80 80`) written at runtime by an unidentified writer | trace the writer or treat as static init → low risk (AST §3.5) |
| O14 | `$1E80` pointer-pair tables: values not coherent RAM pointers as-is (maybe relative/transformed by the `$13A6-$13E0` copy routine) | identify transform before use → port-side check (AST §3.1) |
| O15 | Row-offset/oddity trifecta: `$15D4[6] == $15D4[7] == $32` duplicate; `$1F52` (8 B) referenced nowhere; `$1F5A[6] = $A0` never compared (`LDY #$05`); handler `$14C9` appears in the 11-handler list and in the Stage-0 attract DLI count but not in the dispatch tables — its dispatch path unresolved | small disasm re-check pass → cosmetic (MOD 4c §11, this doc §3.2/§3.7, FEAS §1) |
| O16 | AUDC poly-mask audible meaning (`000/001/101` → square/noise/tone per value) and ch1/ch2 true timbre | Stage 6 by-ear against the step-6 goldens (SND §6 items 1/3) |
| O17 | Title-music re-anchor rules: hold +3 and attract-entry +2 are consistent over all instances; **INIT re-anchor +4 is [H] (single instance)** | one more observed instance (SND/MOD 4e §8) |
| O18 | `$30B2` / `$14` absolute phase is boot-dependent (structure pinned, universal frame offset not) | accept as boot artefact or capture a seed recipe (SND §6 item 4) |
| O19 | `$19E5` legacy POKEY-zeroing blob reachability (currently: none — no-callers `$19xx` region) | keep marked dead; close by decision (SND §6 item 2) |
| O20 | Boot-time target/state initialisation before trace frame 0 (all models seed from frame 0) | boot-up capture if ever needed (MOD 4a/4b/4c scope notes) |
| O21 | Console-input timing shift of the attract animation (step-2 PNG-phase observation; state data neither reproduces nor refutes it) | targeted capture (STA §2.3/§4, TRC §4 item 2) |
| O22 | Attract-timeout window `$01-$7F` intent (mechanism verified; whether the window is deliberate design or a by-product) | decision-grade question, no trace needed (SYM §13 Q5 residual) |
| O23 | RELOAD-label **screen path** (which DL row renders `$05B4-$05B9`) and the P1 window `$05C1-$05C6` | display-side capture in Stage 3 (TRC §2) |

### 9.2 Closed during Stage 1 (settled — see the named doc; do not re-open without new evidence)

| Item | Closed by |
|---|---|
| Title rank re-point writer — **no delayed writer exists**; f85 is the first full VBI after the console-hold exits | MOD 4d §7, TRC §10 |
| `$3089` semantics — write-only play-seconds counter, sole writer `$1041`, `$63/$81` = 99/129 s | TRC §8.1, MOD 4d §1 |
| RELOAD **label write path** — `$1181-$11BC` → `$05B4-$05B9`, table `$1214`, lock-gated (screen row still O23) | TRC §2 `play_fire` |
| `$14` writer — none in image; OS frame pulse; behaviour modelled exactly; port uses its own counter | MOD 4a §3 |
| "`$14` gates spawns" — wrong; gate failure jumps straight into spawn code | MOD 4a §2 |
| "Targets don't spawn in attract" — wrong; attract runs the same spawn system (demo targets) | MOD 4a §2 (STA §2.4 carries the inline correction) |
| Attract timeout — ≈3,841 frames / ≈64 s, window `$01-$7F`, re-init measured f3,554 | TRC §2/§4.3 |
| `$11D5` table meaning — hit-value BCD table indexed by pre-hit type | STA §5.2, MOD 4b §6 |
| Target struct layout (`$3045-$3059`) — full field map | MOD 4a §4 (closes SYM §13 Q11) |
| Explosion-record layout — four 8-byte arrays indexed by **shot slot** (supersedes STA §9.6 Y=3-5 reading) | MOD 4a §8 |
| SFX envelope index — **pre-decrement** | SND §3 |
| Best-score byte mapping (`$04C9` = middle, display CA,C9,C8) | STA §7.1/§9.3 |
| Scores persist into attract; cleared at next START | STA §7.3/§9.4 |
| `$30AE/$30AF` init `00/00`; flags `$30A8/$30A9` init `$01/$01`; re-eval only at expiry VBI | STA §9.1/§9.2, MOD 4d §3 |
| `$3009` is an array (`$3008-$3015`), not a single value | SYM §14 |
| `$D019` never written (earlier claim retracted); COLBK writes only | SYM §11.1/§14 |
| `$155F-$1572` not an orphan — reachable tail of the `$153F` handler | SYM §9/§14 |
| Legacy menu uses direct IOCB0, not DSKINV | SYM §11.2 |
| Collision register semantics (`$D000-$D007` write/read pairing) — residual is O1 only | MOD 4b §2 |
| `$1F6A` consumers — DLI sources (`$1429/$143E/$1456/$1480/$1489/$13FD`, FEAS §2 table); byte-level colour identity now lives in PAL | TRC §1, FEAS §2 |
| Player-0 HSCROL row = counter `$300F` | TRC §2/§4.6 |
| Rank/high-score/message row writers and lifecycles | MOD 4d §7 |
| Console-hold VBI skip ("stalled frames") mechanism | MOD 4d §2 |
| Attract page-flip one-frame lag; `$D01F` bit-0 VBI early exit | MOD 4c §4 |
| Boat drift period 256 frames, zero slip | MOD 4a §3, MOD 4c §7 |
| Title-music cadence (3-frame step) and 128/128 blocks | SND E1 |
| Timeout "4096/68 s" refinement (above); `$3089` phase wording | TRC §4.3/§5 |

## 10. Verification summary (numbers as measured, sources cited)

- **Anchors:** 13/13 live checks (`tools/atari_verify_anchor.py`, GOLD `atari_anchor_verify.json`; RAM-diff byte list in SYM §12). *verified*
- **State captures:** 14 scenarios, **69/69 checks**; two full runs on fresh servers: 0-field manifest diff, all screenshot SHA-256s identical (STA §3/§10). *verified*
- **Traces:** 11 scenarios, 22,071 recorded frames, **83/83 checks**, 27 PNGs (18 first half + 9 second half); two fresh-server full runs → 0 differing fields across all 11 JSONs, **27/27** identical SHA-256s; second half did not perturb the first-half goldens (8/8 JSONs 0-diff, 18/18 PNGs unchanged) (TRC §1/§6). *verified*
- **Models (host-only validators, all exit 0, lead re-ran each twice — byte-identical output):** spawn/RNG **463,260** RANGE_A bytes, 0 mismatches (MOD 4a §10); collision/scoring **2,007,460** bytes, 0 mismatches, 122 collision events = 48 hits + 74 records, hit-set and spawn-timeline cross-checks clean (MOD 4b §10); movement/scroll **2,123,718** bytes (21,894 frames × 97 window bytes), 0 mismatches (MOD 4c §9); flow **1,542,240** bytes (22,032 × 70), 0 mismatches, 3 round-end decisions (f5943/f5971/f7771), 39 excluded INIT-boundary episode frames (MOD 4d §9); sound state **88,284** bytes (`$3084/$3085/$30B2/$3012` × 22,071), 0 mismatches, 122 boom events = 4b's set (MOD 4e §7).
- **Assets:** `extract_atari_assets.py --verify` OVERALL PASS — manifest 48 files sha256/size, 37 byte-exact image round-trips, XEX provenance, determinism (AST §2, lead re-run 2026-12-16).
- **Sound live:** 6 scenarios / 5,250 frames; **15/15** self-checks (trace valid/no drops, snapshot↔writes consistent on every frame); 333/333 music steps; pre-decrement table agreement 100% on the clean scenarios (ch1 267/267 + 573/573, ch2 92/92 + 369/369; p2_fire residuals are documented same-VBI ambiguities) (SND §0-§3, lead re-ran `console_hold`).
- **Palette/tile measurements:** palette fit FEASIBLE on the measured subset (7 NES colours, 186/280 cells conditional); display-variant count 10,524 moving + 847 static tiles vs 512 CHR budget (diagnostic; 36 documented boundary mismatches) (PAL §5, AST §1/lead note).
- **Stage-0 CPU budgets:** Atari ~14-15k active cycles/frame (peak ~15,026 bonus scenario); NES no-kernel mode-0 free **25,040-25,346** cycles/frame; scroll-only kernel ~12.0-12.3k (C OAM) / ~14.5-15.5k est. (asm OAM); full-span kernel leaves only ~4.1-4.5k; C 7-sprite update 3,354-3,665 cycles → asm OAM required (FEAS §1/§4). *verified* measurements.

## 11. Gate status

- **G0 — DECIDED (user, 2026-12-15): option A.** Default GBDK-2020 mapper + CHR-RAM, **no per-frame raster kernel**; moving-row fine-X/coarse variants pre-shifted into tiles/CHR and updated as dirty tiles; static palette/CHBASE bands baked into the four BG palettes/attributes; MMC3 not approved; custom NMI/crt0 optional (~200 cycles, FEAS §5). Working budget: the measured no-kernel ~25k free cycles/frame (FEAS §4). *verified* decision + measurements.
- **G1 — DECIDED (user, 2026-12-15):** 0.8× horizontal fit (256×216, vertical 1:1) accepted for gameplay art and sprites; **fonts/text exempt — ported 1:1 and fitted into 256 px** (layout reflow, not resampling); Stage-0 previews are not the typography reference; widening the play area with 1:1 sprites is deferred until the user playtests and calls for it (FEAS §6, PLN gate notes). Measured text-fit inputs: §3.4-§3.5 above.
- **G2 — OPEN (this step): NES input mapping.** D14 proposal presented in §5 with rationale; the recommendation is to **confirm D14 as-is** (A = fire, B = OPTION, START/SELECT as themselves, D-pad left/right only, controller 2 = player 1). The user confirms or adjusts; no implementation before the answer. *open — decision user's.*
- **G3 — DECIDED (user, 2026-12-15): equivalent software RNG generator preserving the call-site odds is accepted; POKEY LFSR exactness not required.** Full requirement list in §8. *verified decision.*
- **G4 — OPEN, three live items:** (1) the three-GTIA-value probe (`$04/$24/$2A`, §9 O10) before sign-off; (2) 8-sprites-per-line fits with **zero margin** (4 players + 4 missiles; PAL §4) — any extra same-line object overflows, explosions must stay BG/shape-swaps; (3) per-position tiling is infeasible (10,524 moving tiles vs 512/8 KiB CHR) → the **pre-shifted-strip design of G0-option A is the plan, now measured** (AST lead note). Palette-fit verdict PASS on the measured subset, conditional on (1). *open — decisions user's at the point of need.*

---

*End of spec.* Contradiction watch for the lead: every statement this doc still marks *hypothesis*
is itemised in §9.1; the resolved-contradiction pointers are tabulated in §9.2. No existing file
was modified to produce this document.
