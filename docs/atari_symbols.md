# Seawolf II — Atari 8-bit Address Map & Symbols

**Stage 1, step 1 of `PORTING_PLAN.md`.** Produced 2026-12-15 by subagent `s1-symbols`.
Machine-readable companion: [`assets/atari/extracted/atari_symbols.json`](../assets/atari/extracted/atari_symbols.json) (109 symbols, 29 routines; integer addresses).
Live-anchor evidence: [`tests/data/atari_anchor_verify.json`](../tests/data/atari_anchor_verify.json) (13/13 checks pass).

## Evidence base & legend

| Item | Value |
|---|---|
| Game | `xex/Seawolf II.xex`, 14,477 bytes, SHA-256 `70ab562278a5f3216961924775b1b7fa2b5e90eada204e3e645a05f8a3914603` (matches `AGENTS.md`) |
| Load layout | one segment `$6380-$9C00`, entry `$6380`; run segment `$02E0-$02E1` = `$6380` |
| RAM image | `assets/atari/extracted/mem_0400_3BFF.bin`, SHA-256 `c844b16376705f2bf60398a4b31d9b247e17453cec18b969dea41fd560364e5d` |
| Emulator | Altirra (AltirraOS 3.49, XL/XE mode, NTSC), via AltirraBridge Python SDK |
| Stage-0 capture | `assets/atari/runtime/boot/state.json` (regs, ANTIC/GTIA/POKEY/PIA state, DL decode, palette) |

Legend used throughout:

- **[V-live]** — confirmed by a live emulator run (anchor check, poke test, or captured hardware state). Instruction address or capture field cited.
- **[V-stat]** — confirmed statically: reachable-code disassembly + xref (recursive descent from seeds; unreachable blobs excluded and called out).
- **[H]** — hypothesis only; needs live confirmation. Never port based on an [H] item without re-verifying.

Reproduction: `python tools/atari_verify_anchor.py` (boots the XEX fresh, runs 320 attract frames + scripted input, writes the JSON above; see §12).

---

## 1. Memory map overview (`$0400-$3BFF` image window)

| Range | Content | Status |
|---|---|---|
| `$0400-$0432` | CIO/IOCB0 setup blob | [V-stat] unreachable |
| `$0433-$0505` | sparse unidentified data (63/211 nonzero; `2B 2B ... AB AB 8E 84 ...`) | [V-stat] no seeds reach it; content ID open |
| `$0506-$051E` | trampoline blob (rewrites `$0A/$0B`, `$0E/$0F`) | [V-stat] unreachable |
| `$051F-$056E` | **active display list** (80-byte copy window from `$2512`) | [V-live] header `70 70 F0 C4 F6 25 84 84 04 54` matches image bytes at `$051F` |
| `$053A-$054B` | DL rows patched every attract frame (page-flip) | [V-live] source `$2500`, 18 bytes (`$09C6-$09D4`) |
| `$054C-$054F` | message text area (VBI-cleared) | [V-stat] writer `$0A0C`-region; DL-overlap question open (§13 Q6) |
| `$0570-$05C6` | stale text/data: `LINES` + ` .BYTE $42` string at `$0570` | [V-stat] never touched in attract |
| `$05C7-$05CE` | 8 bytes: image `80 90 90 90 90 90 90 80` → **zeroed at runtime** | [V-live] diff; writer unknown (§13 Q7) |
| `$05CF-$05FF` | all-zero gap | [V-stat] |
| `$0600-$0869` | init + foreground loop code | §7 |
| `$086A-$08C0` | title-music player code | §7 |
| `$08C1-$0960` | title-music note/duration tables | [V-stat] indexed by `$30B2` |
| `$0961-$0964` | data `FF FE DC 00` | [V-stat] |
| `$0965-$11D2` | **deferred VBI = entire gameplay simulation** | §8 |
| `$11D3-$1243` | value table `00 01 01 03 03 05 05 10` at `$11D5` + `BONUS...` ASCII strings | [V-stat] bytes; meaning [H] (§13 Q8) |
| `$1244-$13EF` | helper subroutines (§6 table) | [V-stat] |
| `$13F0-$1593` | DLI handlers (+ orphan `$155F-$1572`) | §9 |
| `$1594-$15A8` | DLI timing helper | [V-stat] |
| `$15A9-$15B7` | unclassified (assumed helper tail) | open |
| `$15B8-$15D3` | DLI dispatch tables (hi/lo, 14 entries each) | §9 |
| `$15D4-$15E3` | row-offset table `0A 10 16 1C 22 28 32 32 38 00 01 01 01 01 00 00` | [V-stat] |
| `$15E4-$1997` | **dense unidentified data** (634/948 nonzero) | open — not disassembled this pass (§13 Q9) |
| `$1998-$1AA9` | legacy disk-menu loader | [V-stat] unreachable (§10) |
| `$1AAA-$1AB4`+ | legacy display list + trailing data (585/1355 nonzero `$1AB5-$1FFF`) | [V-stat] unreachable; extent open |
| `$2000-$25FF` | mode-2 charset region (CHBASE `$20`); pages `$2100/$2200/$2300` dense (font), `$2000` sparse | [V-stat] |
| `$2500-$2FFF` | screen RAM region: LMS targets `$25F6/$261E/$266E/$26BE/$2751/$2781/$2E66/$2E8E`; title double-buffers `$28A6-$2Bxx`; live attract diffs cluster `$27BE-$2855` | [V-live][V-stat] |
| `$2D26-$2D75` | source of the second 80-byte init copy at `$070D` — mostly zero (16/80 nonzero, `B5 B6` pairs) | [V-stat] |
| `$3000-$30FF` | game state block (zeroed+reinit at boot; §5.2) | [V-live] |
| `$3100-$32FF` | all-zero gap | [V-stat] |
| `$3300-$37FF` | PMG data region (cleared at init; boat shape cells `$341C/$351C/$3620/$3720`) | §4, §6 |
| `$3800-$3BFF` | mode-4 charset (CHBAS `$38`), dense | [V-stat] |

Outside the window: XEX relocator at `$6380` (sets ZP scratch, jumps to `$0600`); OS ROM `$E45C` = SETVBV, `$E462` = XITVBV.

---

## 2. Zero page (`$00-$FF`)

| Addr | Name | Role | Evidence |
|---|---|---|---|
| `$02-$03`, `$08`, `$0C-$0D` | relocator scratch | set to `$0600`/`0`/`6` by the XEX relocator; unused afterwards in reachable code | [V-stat] |
| `$0A-$0B` | `JMP_INDIRECT_0A` | target of the only indirect code jump `JMP ($000A)` at `$07B7` (attract restart). **= `$0600`** [V-live: probe `zp_000A_target`]. Set at boot by the relocator; legacy blobs rewrite it (`$0506`→`$0600`, `$1998`→`$19B1`) | [V-stat]+[V-live] |
| `$0E-$0F` | legacy ptr | written only by unreachable blobs (values around `$3BFF`); purpose unknown | [V-stat] §13 Q10 |
| `$13-$14` | RTCLOK+1/+2 | OS runtime clock. `$14` = frame counter: read at `$0788`/`$078A` (frame wait), `$086A`/`$086E` (music), `$0B1E`/`$0B2A` (spawn throttle), `$0ECB`/`$0EE9` (music), `$1594` helper. Written only by OS | [V-stat] |
| `$4D` | flag | written 0 at `$0781` (init) and `$0A0A` (VBI); **never read** in reachable code — vestigial (legacy wrote it at `$19EB`) | [V-stat] |
| `$4E-$4F` | palette masks | read at `$097E`/`$0980`/`$0988`/`$098A`: VBI mixes `$15AC`/`$15AF`(+Y) `EOR $4F` / `AND $4E` → `$15B2`/`$15B5`(+Y). **Never written** in reachable code — values come from boot RAM | [V-stat] §13 Q11 |
| `$C0-$C3` | scratch ptr pairs | VBI 16-byte block copies (missiles/targets): written `$0A3C-$0AAA`, read `($C0),Y` `$0A4A`, `($C2),Y` `$0A73` | [V-stat] |
| `$C4-$C5` | explosion ptr | set `$0D8E`/`$0DA6`/`$0DB6`; used `($C4),Y` by helper `$12E3` | [V-stat] |
| `$C6-$C7` / `$C8-$C9` | copy src/dst | helper `$139E` (16-byte block copy): src set `$13AC`/`$13CD`, dst set `$13B8`/`$13DB` | [V-stat] |
| `$CA-$CD` | bonus-msg ptrs | two source pairs for title bonus text: set `$0B62-$0B88` (page chosen by `$04CE`); read `$07C6` (`($CA),Y`→`$28CE`/`$2B4E`/`$29E6`) and `$07D1` (`($CC),Y`→`$296E`/`$2BEE`/`$2A86`) | [V-stat] |

---

## 3. OS area (`$0200-$03FF`)

| Addr | Name | Role | Evidence |
|---|---|---|---|
| `$0200-$0201` | VDSLST | DLI vector. Every VBI sets it to `$13F0` (`$0965-$096C`). Live value at frame pause: `$14A7` | [V-live] |
| `$0222-$0223` | (VVBLKI per docs) | never written by the game; live value `$C00C` | [V-live] §13 Q12 |
| `$0224-$0225` | VVBLKD | deferred-VBI vector = **`$0965`**. Installed `$076D-$0776`: `LDX #$09`/`LDY #$65`/`LDA #$07`/`STA $0224`/`JSR $E45C` (SETVBV) | [V-live] |
| `$022F` | SDMCTL (Altirra symbol) | init writes `$3E` (`$0758`); game start writes `$00` (`$085E`). Altirra ANTIC state reports `DMACTL=$3E` during attract. Functional effect unclear | [V-live] §13 Q13 |
| `$0230-$0231` | SDLSTL | display list pointer = `$051F` (init `$074C-$0753`). Live ANTIC `DLISTL/H = $1F/$05` | [V-live] |
| `$026F` | GPRIOR (Altirra symbol) | init writes `$11` (`$0765`); OS VBI loads GTIA `$D010` PRIOR from here — live `PRIOR=$11` confirms the path | [V-live] |
| `$0278` | STICK0 | JOY0 X/Y shadow (OS-filled); read `$0E08`/`$0E18` | [V-stat] |
| `$0284` | STRIG0 | TRIG0 shadow; read `$0E66` (fire) | [V-stat] |
| `$02C0-$02C3` | — | copied from `$1F61` at init (9-byte loop `$065C`) but otherwise unused | [V-stat] |
| `$02C4-$02C8` | COLOR0-4 | GTIA color shadows (image `2E 0C C4 00 36`); OS VBI drives `$D018-$D01B`; **DLI bands reprogram palette live** (live `COLPF2`/`COLBK` = `$98` at capture) | [V-live] |
| `$02E7-$02E8` | — | written only by the unreachable disk-menu blob | [V-stat] |
| `$02F4` | CHBAS | char-base shadow = `$38` (mode-4 charset `$3800`) at init (`$0702`); OS VBI restores CHBASE from here; DLI bands override per-row (mode-2 = `$20` → `$2000`; live CHBASE = `$20`) | [V-live] |
| `$02FC` | CH (repurposed) | console-key latch: `$FF` at init (`$0785`); `$0A` while SELECT/OPTION held (`$0826`/`$0847`), restored on release (`$0830`/`$0851`); foreground tests `== $0A` at `$078E`→`$0854`; VBI tests at `$09E8` (POKEY mute path). Keyboard otherwise unused | [V-stat] |
| `$0300-$030B` | IOCB0 | touched only by the unreachable legacy blob (disk read: `$0301=1`, `$0302=$52`, buffer `$0304-$0305`, completion `$030A-$030B`, wait `$0303`) | [V-stat] |

## 4. Hardware registers touched

| Reg | Addr | Use | Evidence |
|---|---|---|---|
| HPOSP0-3 | `$D000-$D003` | player X: every VBI from `$303B-$303E` (`$0992-$099B`); DLI band-4 also from `$302F-$3032` (`$1462`) | [V-stat] |
| `$D004-$D007` | "missile X" | written from `$302B-$302E` (`$0A2C` loop); VBI copies `$D000-$D007`→`$3095-$309C` (`$09B8`) then writes HITCLR (`$09C3`). Readback semantics open | [V-stat] §13 Q4 |
| COLBK | `$D01A` | written at 6 sites: `$13FD` (DLI head, value from `$1F73`), `$1419`, `$1444`, `$1495`, `$1554`, `$1588`. **The game never writes `$D019` anywhere** (earlier claim wrong — `$14ED` is `PHA`) | [V-stat] |
| GRACTL | `$D01D` | `= $03` at init (`$075B`); live `GRACTL=$03` | [V-live] |
| HITCLR | `$D01E` | Altirra-verified name; written `$09C3` right after the `$D000-$D007` copy | [V-stat]+Altirra disasm |
| CONSOL | `$D01F` | polled: SELECT bit1 (`$0812`), OPTION bit2 (`$0833`), START bit0 (VBI `$09D6`). Live `CONSOL=$08`, `consol_in=$0F` | [V-live] |
| HSCROL | `$D404` | DLI bands write per-row values (e.g. `$14FC` loads `$3009,X`, `$14FF` stores) | [V-stat] |
| PMBASE | `$D407` | init writes `$30` (`$06FB-$06FD`; **only write in image**) → PM base `$3000`; shape cells `$341C`/`$351C`/`$3620`/`$3720`. Live reg confirms `$30` | [V-live] |
| CHBASE | `$D409` | per-band DLI writes (mode-2 = `$20`; e.g. `$14F3`); restored by OS VBI from `$02F4`; live = `$20` | [V-live] |
| NMIST | `$D40A` | ack `$20` in DLI head (`$13F4`/`$13F7`/`$13FA`, ×3) and band-10 (`$14F0`/`$14F9`) | [V-stat] |
| NMIEN | `$D40E` | `= $C0` every VBI (`$096F-$0971`); live confirms | [V-live] |
| NMIRES | `$D40F` | Altirra symbol; written `$00` at game start (`$0861`) | [V-stat]+Altirra disasm |
| POKEY | `$D200-$D20F` | AUDF/AUDC from shot tables (`$1EA2`/`$1EC2`→`$D201`/`$D200`, ctr `$3084`) and explosion tables (`$1EE2`/`$1F02`→`$D203`/`$D202`, ctr `$3085`); muted at init (`$062D-$0639`) and CH-latch path (`$09EF-$09FA`); IRQEN `$D20F` = 3 (`$0760`) | [V-stat] |

Altirra disassembler cross-checks performed via `disasm()` during the anchor run: `$09C3`→HITCLR `[$D01E]`, `$13FD`→COLBK `[$D01A]`, `$0758`→SDMCTL `[$022F]`, `$0765`→GPRIOR `[$026F]`, `$06FD`→PMBASE `[$D407]`, `$0861`→NMIRES `[$D40F]`. All recorded in the verify JSON `probes` section.

---

## 5. Game state variables

### 5.1 OS-var block `$04C0-$04CE`

| Addr | Name | Role | Evidence |
|---|---|---|---|
| `$04C0-$04C5` | SCORE | player scores, BCD, **interleaved**: P0 = `$04C0`/`$04C2`/`$04C4`, P1 = `$04C1`/`$04C3`/`$04C5` (selected by `$04C7`); displayed `$0FB3-$0FC2` via `$1343`; updated `$0D4D-$0D5F`; cleared at init (`$061C` loop) | [V-stat] |
| `$04C6` | MODE_FLAG | 1 = attract/title, 0 = gameplay. Written `$0602` (=1, attract/restart init), `$0619` (=0, game-start init), `$0864` (=0, foreground START), `$09E2` (=0, VBI START press), `$1121` (=0, bonus-time continuation) and `$1128` (=1, bonus-time return to attract). Read `$0798`, `$09C6`, `$0A03`, `$1022`/`$1044` (timer gating). **Live: 1 after boot, 0 after START** | [V-live] |
| `$04C7` | PLAYER_SEL | 0/1; toggled on SELECT at `$0821` (`EOR #1`, release-wait `$0829-$0830`); read `$0E48` (fire), `$0FA6` (score display). **Live: toggles 0→1** | [V-live] |
| `$04C8-$04CA` | BEST_SCORE | best score, stored byte-reversed vs current (`$04CA`←`$04C0`, `$04C9`←`$04C2`, `$04C8`←`$04C4`); update `$1056-$1083`, compare `$105B` | [V-stat] |
| `$04CB` | UNUSED | set `$0F` at init (`$0667`); never read | [V-stat] |
| `$04CC-$04CD` | TIMEOUT | 16-bit attract countdown (low/high): init `$00`/`$8F` (`$0607-$060C`); VBI decrement with borrow (`$099D-$09AD`); re-armed `$8F00` at `$10CF` (gameplay, post-bonus); zeroed at game start (`$0622`/`$0625`) and restart (`$07B1`/`$07B4`). Foreground restarts when high byte ∈ `$01-$7F` (`$07A8-$07B7` → `JMP ($000A)` → `$0600`), i.e. after ~4096 frames ≈ 68 s. **Live-verified by poke** (`$04CD=$7F` → re-init observed) | [V-live] |
| `$04CE` | LEVEL | difficulty/level flag: toggled on OPTION at `$0842` (`EOR #1`); image initial 0; read `$0710` (screen variant), `$0B19`/`$0B2A` (spawn interval), `$1009` (rank string offset). **Live: toggles 0→1** | [V-live] |

### 5.2 Game block `$3000-$30B2`

| Addr | Name | Role | Evidence |
|---|---|---|---|
| `$3000` | GATE | init gate/counter: zeroed `$0616`/`$062A` + clear loop `$064C`; `INC $3000` at `$0779` (init tail); VBI early-exit gate `$09B0` (if 0 → `JMP $E462` XITVBV). Steady state 1; transiently 0 during restart init (live-observed) | [V-live] |
| `$3001` | START_FLAG | START-pressed flag: `INC` by VBI on START press (`$09DD`); consumed by foreground `$0854` (→ game start); cleared `$077E` | [V-stat] |
| `$3002` | DLI_EVENT | current DLI event index (0-13): cleared each VBI (`$0976`); `INC` at DLI tails (`$14B6`/`$1562`); read by handlers (`$1498`/`$14AA`/`$14E5`/`$14F6`/`$1508`/`$1539`/`$1542`/`$1557`). **Indexing (lead-verified):** each handler loads X = `$3002` and reads its `$3008,X`/`$3009,X` data with that X; the shared tail at `$14B6` then does `INC $3002` and selects the *next* handler from `$15B8,X`/`$15C6,X` using the pre-increment X. This is the normal index-then-increment pattern, not a stale-X bug: the `$1453` tail loads X=0 and so selects `$14A7` as the next handler. | [V-stat] |
| `$3007` | LOOPCTR | missile-scan loop counter: written `$0A37`/`$0A85`, read `$0A3E`/`$0A8C` | [V-stat] |
| `$3008-$3015` | SCROLL_TAB | per-DLI-event HSCROL/scroll values: written `$0C71` (spawn), `$1288`/`$12B2`/`$12BF`/`$12DF` (helper `$1277`), `$1397` (helper `$136D`); read `$127F`..., DLI bands `$149E`/`$14B0`/`$14FC` (`$3009,X`), `$1548`, `$157C`. FEASIBILITY claim: player-0 row = slot `$300F`, player-1 = `$3010` [H] | [V-stat]/[H] |
| `$3012` | SCRATCH | written 0 at `$09FD` (VBI mute path); never read | [V-stat] |
| `$3023-$302A` | SHOT_LIFE | shot lifetimes: written `$0D6D`/`$0E96`/`$0EB7`/`$0EBA`/`$0EC4`/`$0ED1`/`$0EDD`; DEC ×2/frame (`$0EB7` region); read `$0AA4`/`$0EB2`/`$0EBD`/`$0ED4`; cleared init `$06AB` | [V-stat] |
| `$302B-$302E` | MISSILE_X | missile X → `$D004+Y` (`$0A2C` loop); written `$06A8`/`$0D6A`/`$0E91`/`$0EE0`/`$113C-$1145` | [V-stat] |
| `$302F-$3032` | PLAYER_X | player/sub X: DLI band-4 writes `$D000+Y` from here (`$1462`); written `$06AE`/`$1164-$116D` | [V-stat] |
| `$3033-$303A` | UNUSED | no reads/writes in reachable code | [V-stat] |
| `$303B-$303E` | BOAT_X | boat (surface unit) X: init from `$0941-$0944` (`$069B` loop; image bytes `40 48 C0 C8` verified); drift `$11C4-$11CD` (when `($14)&$FF==0`: INC `$303B`/`$303C`, DEC `$303D`/`$303E`); copied to `$D000-$D003` every VBI (`$0994`) | [V-stat] |
| `$303F` | RELOAD_LOCK | reload lockout: DEC `$0E60`; compared to `$98` `$0E7F`; also touched `$1186` | [V-stat] |
| `$3041` | AMMO | depth charges: DEC `$0E70` (& `$3` wrap handling `$0E78`); read `$0E73`/`$0E86`/`$0E9E`; shot-speed index `$1190` (ASL ×3 + ADC #5) | [V-stat] |
| `$3043` | COOLDOWN | firing cooldown: DEC `$0E55`; reload `$0E6D`; read `$0E50` | [V-stat] |
| `$3045-$3047` | TARGET_TYPE | target types (recon: 3 slots; types 1-7 live, 8-10 hit-anim, 11 respawn [H]): written `$0B0A` (spawn), `$0C65`, `$138E` (reset); read `$0AD9`/`$0C07` | [V-stat]/[H] |
| `$3048-$3059` | TARGET_AUX | per-target aux fields: anim/state/hit timers (`$3048` cmp #8/#0B at `$0DC4`/`$0DE2`; written `$0B13`/`$0C62`/`$0D62`/`$0DE2`/`$1391`); stride-3 pos/flag triples `$304B`/`$304E`, `$3051`/`$3054` (written `$0AE9-$0C8E` region); `$3055` read `$0F77` (SFX select). Exact struct layout = Stage-2 spec task. Live diffs show targets active during attract demo | [V-stat]/[H] |
| `$305A-$3072` | EXPLO_AUX | explosion/anim aux: `$305A`/`$3062`/`$306A` written `$0D0E`/`$0D16`/`$0D1C`, read `$0D80-$0D9A`; `$3072` used by helper `$12E3`, written `$0D21`/`$12E8` | [V-stat] |
| `$307A` | SPAWN_TOGGLE | written `$0B50`, read `$0B49` | [V-stat] |
| `$307B` | SCROLL_PHASE | title scroll phase: init `$9F` (`$06B9`); DEC `$0B58`; at `$10` → sets bonus-msg ptrs (`$CA-$CD`); at `$FF` → reset `$4F` + DL row shift via `$15D4` table + `$30B0=1`. Live: `$9F` in attract | [V-live] |
| `$3084-$3085` | SND_CTR | SFX countdowns: `$3084` shot sound (set `$20` `$0E9B`; DEC `$0EF4`; POKEY from `$1EA2`/`$1EC2`); `$3085` explosion (set `$0D75`/`$0F09`; POKEY from `$1EE2`/`$1F02`); cleared each frame in attract (`$079F`/`$07A2`); read `$0EEF`/`$0F04` | [V-stat] |
| `$3087-$3089` | TIMER | mission timer: `$3087` seconds BCD (init `$99` at `$076A`), `$3088` frame divider 0-59, `$3089` minutes. Decrements `$3087` **only in gameplay** (`$1022` gates on `$04C6`; `$1027-$103D`: INC `$3088`; on `$3C` wrap SED/SEC/SBC #1 → `$3087`; `$1041` INC `$3089`). `$3087==0` → time-up path (`$104D-$1056` → best-score compare `$1058+`). Displayed `$0FE7` via `$1343`; read `$0C35`. **Live: frozen in attract (`$99`/`$00` after 320 frames), ticks in game (`$97` after 130 frames)** | [V-live] |
| `$308D-$308E` | MSG_PARAM | `$308D` written `$06BE`, read `$0E0F`/`$0E1F`/`$0E2A`/`$0E8E`; `$308E` written `$06C3`. Role unconfirmed | [V-stat] |
| `$3093` | SCRATCH | written `$0EA7` (fire); never read | [V-stat] |
| `$3095-$309C` | COLLISION_LATCH | copied from `$D000-$D007` every VBI (`$09B8-$09C3`), then HITCLR written; read `$0CC9`/`$0CEF` (collision checks). Bit semantics open (§13 Q4) | [V-stat] |
| `$30A5` | MSG_TIMER | message timer: set `$20` `$0C46`; DEC `$0A0C`; on zero VBI clears `$054C-$054F` | [V-stat] |
| `$30A6` | LEVEL_NUM | level/wave counter: INC `$1089`; read `$1097`/`$1130` | [V-stat] |
| `$30A8-$30A9` | BONUS_FLAG | `$30A8` set `$10C9`, cleared `$10B4`, read `$0E4B`/`$10D9`/`$1135` (init `$066C`); `$30A9` set `$066F`, read `$10DC`/`$115D` | [V-stat] |
| `$30AA-$30AC` | SCRATCH | VBI scratch (accessed across `$0CF9-$13EC`) | [V-stat] |
| `$30AD` | MSG_COPY_CTR | written `$11A5`/`$11B3`/`$1246`/`$1254`, read `$1257` (helper `$1244`) | [V-stat] |
| `$30AE-$30AF` | BONUS_THRESH | BCD pair: `$30AF` init 5 (`$108F-$1094`); `$30AE` += `$45` at `$108C` (SED); compared `$10BA`/`$10BE`; written `$0DC6`/`$1094`/`$10A2`/`$10FB`/`$1103`; read `$0DEC`/`$109C`/`$10A5`/`$10C4`/`$10F5`/`$10FE`/`$1109`/`$110F` | [V-stat] |
| `$30B0-$30B1` | SCREEN_FLAGS | title double-buffer flags: `$30B0` set `$0BFD`, consumed `$07BA` (cleared `$07C1`) → copy (`$CA`)/(`$CC`) sources to `$28CE`/`$2B4E`/`$29E6`; `$30B1` set `$0B93`, consumed `$07DF` (cleared `$07E6`) → restore copy to `$28A6`/`$2B26`/`$2A0E`/`$2946`/`$2BC6`/`$2AAE` | [V-stat] |
| `$30B2` | MUSIC_STEP | title music step: INC `$0872`; read `$0888`/`$08B3` (indexes tables from `$08C1`). Live: `$60` in attract | [V-live] |

---

## 6. Routines (start–end inclusive half-open `[start,end)`, callers)

Full machine-readable list in `atari_symbols.json` → `routines`. Summary:

| Routine | Range | Description | Callers |
|---|---|---|---|
| INIT_ATTRACT | `$0600-$0611` | attract/restart head: `$04C6=1`, timeout `$00`/`$8F`, JMP `$0628` | `JMP ($000A)` `$07B7`; relocator |
| INIT_GAME | `$0612-$0627` | game head: clear `$3000`, `$04C6=0`, scores, timeout; falls into shared | `$0867` |
| INIT_SHARED | `$0628-$0787` | clears (`$3000` page, `$3300-$37FF`), POKEY silence, colors `$1F61`→`$02C0`, DL template `$2512`→`$051F` (+ 2nd 80-B copy from `$2D26` at `$070D`, source mostly zero), CHBAS/PMBASE/SDLSTL/SDMCTL/GPRIOR/GRACTL/IRQEN, timer `$99`, VVBLKD+SETVBV installs VBI `$0965`, CH latch `$FF`, INC `$3000` | `$060F`, `$0627` |
| MAIN_LOOP | `$0788-$0869` | frame wait on `$14`; CH latch dispatch; attract SFX clear + music; timeout check → `JMP ($000A)`; double-buffer copies; SELECT/OPTION toggles with release-waits; START → `$085C` (`$022F`/`$D40F`/`$04C6`=0, JMP `$0612`) | init, itself |
| TITLE_MUSIC | `$086A-$08C0` | music player, steps `$30B2`, tables `$08C1+`, POKEY | `$07A5` |
| VBI_GAMEPLAY | `$0965-$11D2` | **the whole simulation** (§8); exits `JMP $E462` (XITVBV) at `$11D0` | OS via VVBLKD |
| MSG_COPY_1244 | `$1244-$125F` | 6-char mission message → screen (ctr `$30AD`) | `$1156`, `$117E` |
| BCD_TO_26BE_1260 | `$1260-$1276` | BCD byte → 2 ASCII chars `$26BE,Y` | `$110C`, `$1112`, `$1117` |
| ROW_SCROLL_1277 | `$1277-$12E2` | row-scroll helper (counters `$3008+`, wrap 0-3, DL rows via `$15D4`) | `$0AF8`, `$0B3A`, `$0B40`, `$0B46`, `$0E35` |
| EXPLO_DRAW_12E3 | `$12E3-$1342` | explosion frame via (`$C4`) + `$3072`/`$305A` | `$0D97`, `$0DBE` |
| BCD_TO_0580_1343 | `$1343-$1357` | BCD pair → `$0580,Y` display area | `$0FB6`, `$0FBC`, `$0FC2`, `$0FEA` |
| BCD_TO_2ED6_1358 | `$1358-$136C` | BCD pair → `$2ED6,Y` | `$0FFA`, `$1000`, `$1006` |
| RESET_ROW_136D | `$136D-$139D` | reset DL row + clear target slot | `$0DEF` |
| COPY16_139E | `$139E-$13EF` | 16-byte block copy (`$C6`)→(`$C8`) | `$0C5F`, `$0DDA` |
| DLI handlers ×11 | §9 | `$13F0`,`$140C`,`$1428`,`$1453`,`$14A7`,`$14C9`,`$14EB`,`$1505`,`$1522`,`$153F`,`$1573` | DLI dispatch |
| TIMING_HELPER_1594 | `$1594-$15A8` | dummy-write loop paced by `$14` (span to `$15B7` assumed) | `$154E`, `$1582` |
| MENU_LEGACY_1998 | `$1998-<$1AAA` | unreachable disk menu (§10) | none |
| TRAMPOLINE_0506 | `$0506-$051E` | unreachable; rewrites `$0A/$0B`, `$0E/$0F` | none |
| IOCB_BLOB_0400 | `$0400-$0432` | unreachable CIO setup | none |

---

## 7. Init & foreground flow

1. **Relocator** (`$6380`, outside image window): sets ZP scratch (`$0A/$0B` = `$0600`), jumps to `$0600`.
2. **INIT_ATTRACT** `$0600`: `$04C6=1`, timeout `$04CC`/`$04CD` = `$00`/`$8F` → JMP `$0628`.
   **INIT_GAME** `$0612` (START path): clears `$3000`, `$04C6=0`, scores `$04C0-$04C5`, timeout = 0 → falls into shared.
3. **INIT_SHARED** `$0628-$0787`: state clears; POKEY muted; colors; DL build (`$2512`→`$051F`, plus 80-B copy from `$2D26`); `$02F4=$38`, `$D407=$30`, SDLSTL, `$022F=$3E`, `$D01D=$03`, `$D20F=$3`, `$026F=$11`; timer `$3087=$99`; **VVBLKD `$0965` installed via SETVBV (`$E45C`) at `$076D-$0776`**; CH latch `$FF`; `INC $3000`.
4. **MAIN_LOOP** `$0788`: waits `$14` change; checks latch; attract work (music `$086A`, SFX counters); timeout window `$07A8-$07B7` → `JMP ($000A)`; screen double-buffer copies gated by `$30B0`/`$30B1`; console handling (SELECT `$0812-$0830`, OPTION `$0833-$0851`, START `$0854`→`$085C`→`$0612`).

## 8. VBI / game loop architecture

The **deferred VBI at `$0965` is the entire game simulation** (foreground only does console/timeout/screen-buffer work). Per invocation it:

1. Sets VDSLST = `$13F0` (`$0965-$096C`), NMIEN = `$C0` (`$096F-$0971`), clears `$3002`, does the palette mix (`$0979-$0990`, masks `$4E`/`$4F`).
2. Copies boat X `$303B-$303E` → `$D000-$D003` (`$0992-$099B`).
3. Countdown timeout `$04CC-$04CD` with borrow (`$099D-$09AD`).
4. Gates on `$3000` (early exit → XITVBV `$09B0`).
5. Collision latch: copy `$D000-$D007` → `$3095-$309C` (`$09B8`), write HITCLR `$D01E` (`$09C3`).
6. Attract branch (`$04C6`==1): page-flip DL patch `$053A-$054B` from `$2500` (`$09C6-$09D4`); console scan — START → `INC $3001` (`$09D6-$09DD`), `$04C6=0` (`$09E2`); CH-latch `$0A` → POKEY mute (`$09E8`, `$09EF-$09FA`, writes `$3012`=0 `$09FD`).
7. Gameplay simulation: shots/targets/boats, spawn logic (`$0B0A`+ via `$139E`), score BCD ops (`$0D4D-$0D5F`), SFX table output, boat drift (`$11C4-$11CD`), bonus logic (`$108C-$1128`), timer (`$1022-$1044`), time-up/best-score (`$104D-$1083`).
8. Exits `JMP $E462` (XITVBV) at `$11D0`.

## 9. DLI system

- **Chain**: every VBI arms VDSLST = `$13F0` (head). Head: NMIST ack ×3 (`$13F4`/`$13F7`/`$13FA`), COLBK from `$1F73` (`$13FD`), sets VDSLST = `$140C` (`$1402`/`$1407`), RTI.
- **Dispatch tables**: `$15B8` (hi) / `$15C6` (lo), 14 entries each. Each handler loads X = `$3002` before the shared tail; the tail at `$14B6` increments `$3002` and selects the next handler from the table with the pre-increment X (normal index-then-increment pattern, see §5.2). Verified full tables: hi `14 15 14 14 15 14 15 14 15 14 14 14 14 14`, lo `A7 3F A7 A7 73 EB 05 A7 22 A7 A7 A7 A7 A7` → `$14A7`×9, `$153F`, `$1573`, `$14EB`, `$1505`, `$1522` — **all 14 point at seeded handlers**.
- **Band handlers** doing per-row work: CHBASE writes (e.g. `$14F3`), HSCROL from `$3009,X` (`$14FC`/`$14FF`), COLBK (`$1419`/`$1444`/`$1495`/`$1554`/`$1588`), HPOSP from `$302F-$3032` (band-4, `$1462`), NMIST acks (`$14F0`/`$14F9`), event-index INC (`$14B6`/`$1562`), JSR timing helper (`$154E`, `$1582`).
- **`$155F-$1572` is NOT orphan** (lead-verified): it is the in-game continuation of the `$153F` handler. At `$155A` the handler tests `$04C6`; `BNE $1562` (attract) runs `INC $3002`/`STA $0200-0201`/`PLA/TAX/PLA/RTI`, while the fallthrough at `$155F` is `JMP $14B6` (the shared DLI tail). The `$153F` handler therefore spans `$153F-$1573`.

## 10. Legacy & unreachable code

| Blob | Range | Notes |
|---|---|---|
| IOCB/CIO setup | `$0400-$0432` | IOCB0 init + `JSR $E453`; no callers |
| Trampoline | `$0506-$051E` | sets `$0A/$0B`=`$0600`, `$0E/$0F`=`$3BFF`; no callers |
| Disk menu | `$1998-$1AA9` (end unconfirmed; legacy DL starts `$1AAA`) | sets `$02E7`/`$02E8` + `$0E`/`$0F`, `$0A`/`$0B`=`$19B1`, SDLSTL=`$1AAA`, CHBAS=`$18`, `$022F`=`$22`, SETVBV, `$D40E`=`$40`, palette anim from `$13`/`$14`→`$02C6`/`$02C8`, console wait `$D01F`, **direct IOCB0 disk read** (not DSKINV), `JMP $0600` |
| Legacy DL | `$1AAA-...` | `70 70 70 ... 42 11 17 42 39 17 ...`; referenced only by the menu blob |
| Vestigial JMP | `$1696` | bytes `4C 98 19` (JMP `$1998`) inside a data region — linear-disasm artifact zone |
| (not legacy) | `$155F-$1572` | reachable tail of the `$153F` DLI handler — see §9 |

## 11. Recon-claim verdicts

| # | Claim (earlier recon / FEASIBILITY) | Verdict | Evidence |
|---|---|---|---|
| 1 | `$14ED` writes `#$20` to `$D019` | **WRONG** | `$14ED` = `PHA`; `$D019` is never written anywhere in the image. Writes are to `$D01A` (COLBK) at `$13FD`/`$1419`/`$1444`/`$1495`/`$1554`/`$1588` |
| 2 | Legacy menu uses DSKINV vector | **WRONG** | menu does direct IOCB0 CIO (`$0301=1`, `$0302=$52`, buffer `$0304`, wait `$0303`) |
| 3 | `$000A`/`$000B` = `$0600` (restart target) | **CONFIRMED** [V-live] | probe `zp_000A_target` = `$0600`; timeout poke test restarts via `$07B7` |
| 4 | Timer counts down during play | **CONFIRMED** [V-live] | frozen in attract (`$99`/`$00` after 320 f), ticks in game (`$97` after 130 f); gate `$1022` on `$04C6` |
| 5 | SELECT/OPTION toggle state; START enters game | **CONFIRMED** [V-live] | `$04C7` 0→1, `$04CE` 0→1, `$04C6` 1→0 |
| 6 | Timeout → restart via `$000A` | **CONFIRMED** [V-live] | poke `$04CD=$7F` → 4 frames → re-init (`$04CD=$8E`, `$3000=1`) |
| 7 | PMG at `$3300-$37FF` | **REFINED** | PMBASE written `$30` (`$06FD`) → base `$3000`; data/cells `$3300-$37FF`; boat frames at `$341C`/`$351C`/`$3620`/`$3720` (copied `$067E-$0697` from `$0945` sources, image bytes verified) |
| 8 | Per-row HSCROL + CHBASE switching in DLIs | **CONFIRMED** | band-10 handler `$14EB`: `$D409` write `$14F3`, `$3009,X`→`$D404` `$14FC-$14FF`; live CHBASE/HSCROL dynamic |
| 9 | Collisions via `$D000` reads + latch | **PARTIAL** | copy `$D000-$D007`→`$3095-$309C` (`$09B8`) + HITCLR write (`$09C3`, Altirra-verified) confirmed; bit semantics unverified (§13 Q4) |
| 10 | `$022F` role | **OPEN** | Altirra symbol SDMCTL; init `$3E`/start `$00`; ANTIC DMACTL reports `$3E` in attract; effect unclear |
| 11 | `$026F` = GTIA PRIOR shadow | **CONFIRMED** | Altirra GPRIOR; init `$11` (`$0765`); live PRIOR = `$11` |
| 12 | Stale string near `$0566` reads "LINES .BYTE $242" | **CORRECTED** | string is at **`$0570`**, reads `LINES` + ` .BYTE $42`; outside the 80-byte DL copy window |
| 13 | `$3009` = single scroll value | **CORRECTED** | `$3008-$3015` is an array; DLI reads `$3009,X` (X = event index) |
| 14 | `$11D5` = score-value table | **BYTES CONFIRMED, MEANING [H]** | image bytes `00 01 01 03 03 05 05 10` verified at `$11D5`; `BONUS...` strings follow; function unproven |
| 15 | `$155F` is a (separate) DLI handler | **REFINED** | not a handler start and not a chain-table entry, but it is the reachable in-game fallthrough of the `$153F` handler (`JMP $14B6` at `$155F`, `$04C6 == 0`); not orphan code |
| 16 | 9-byte color init `$1F61` → `$02C0-$02C8` | **CONFIRMED** | bytes `0C 0C 0E 0E 2E 0C C4 00 36` verified in image; loop `$065C` |

## 12. Live verification summary

`tools/atari_verify_anchor.py` (helpers in `tools/atari_live.py`) — 13/13 pass, full record in `tests/data/atari_anchor_verify.json`:

`ram_image_diff_count` (85 bytes, all ranges listed) · `attract_flag_04C6==1` · `dl_header_at_051F` · `dl_jvb_selfloop` · `dl_template_2512` (25 row-patch diffs) · `vdslst_in_dli_set` (`$14A7`) · `vvblkd==0965` · `timer_frozen_in_attract` · `select_toggles_04C7` · `option_toggles_04CE` · `timeout_restart_via_000A` · `start_enters_game_04C6==0` · `timer_ticks_in_game`.

RAM diff ranges vs load image (85 bytes): `$04C6`, `$04CC-$04CD`, `$0529`, `$052C`, `$052F`, `$0532`, `$0535-$0536`, `$0538`, `$053A-$054B`, `$05C7-$05CE`, `$27BE-$27C5`, `$27EE-$27F5`, `$281F-$2825`, `$284F-$2855`, `$3009`, `$300B-$300D`, `$3046-$3047`, `$3049-$304B`, `$304F-$3050`, `$3052-$3056`, `$307B`, `$3088`, `$30B2` — consistent with: runtime DL row patches, `$05C7+` zeroing, attract-demo targets (`$3046+`), scroll phase, music step.

## 13. Open questions

1. **`$D004-$D007` / collision semantics** — what do reads of `$D000-$D007` return (positions? collision bits?), and which latch bits map to which collisions? Needs a live poke/read experiment with GTIA docs. Closes §4, §5.2 `COLLISION_LATCH`.
2. **`$022F` (SDMCTL/DMACTL)** — exact effect of `$3E`→`$00` transition at game start.
3. **`$4E`/`$4F` palette masks** — never written by reachable code; what sets them (boot RAM contents? OS?), and who consumes `$15B2`/`$15B5`?
4. **`$0E`/`$0F` + `$3BFF`** — purpose of the legacy-blob writes.
5. **Timeout semantics** — confirmed mechanism; exact frame count (≈4096?) and whether the `$01-$7F` high-byte window is intentional.
6. **`$054C-$054F` inside the DL span** — how VBI writes coexist with DL execution (rows repurposed during messages?).
7. **`$05C7-$05CE` zeroing** — writer not found; image bytes `80 90 90 90 90 90 90 80` suggest DL-ish control data.
8. **`$11D5` table meaning** — score-per-target-type hypothesis unproven.
9. **`$15E4-$1997` dense data** (634/948 nonzero) — unidentified; likely graphics/font-adjacent. Also `$0433-$0505` sparse data and `$1AB5-$1FFF` trailing legacy data.
10. **`$0222` (VVBLKI?) = `$C00C`** — why that value; is it truly unused?
11. **Target struct layout** (`$3045-$3059`, stride-3 fields) — needs trace-guided Stage-2 work.
12. **`$1F6A` second color group** — consumer unidentified.
13. **`$2D26` copy destination** — the `$070D` copy's target register not yet pinned down (source mostly zero, so low risk).

## 14. Corrections log

- `$D019` write claim (§11 #1) — retracted.
- `$155F` "handler" claim (§11 #15) — retracted; orphan.
- Stale-string address/content (§11 #12) — corrected to `$0570` / `.BYTE $42`.
- `$3009` single-value claim (§11 #13) — corrected to array.
- Legacy menu "DSKINV" claim (§11 #2) — corrected to direct IOCB0.
- **Lead review (same day):** `$155F-$1572` reclassified from orphan to the reachable in-game continuation of `$153F` (routine range `$153F-$1573`; `BNE $1562` / fallthrough `JMP $14B6` at `$155F`); `$04C6` write sites completed (`$0619`, `$1121`, `$1128`); DLI dispatch indexing reworded (load X, then tail `INC` + index with pre-increment X); `$3000` INC wording fixed. Spot-checks against the load image: no store of any addressing mode to `$D019`; six stores to `$D01A` at the listed sites; chain tables; `$022F`/`$026F`/`$D409` write sites; `$0570` text; nonzero counts. Lead re-ran `tools/atari_verify_anchor.py`: 13/13 checks pass.