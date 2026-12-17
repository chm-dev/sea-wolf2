# Seawolf II — Atari reverse-engineering models

Validated Python models of recovered Atari subsystems, per `PORTING_PLAN.md` §6
("Deep RE + validated Python model for any subsystem just before it is ported").
Every claim is tagged: **[V-stat]** from the reachable disassembly
(`docs/atari_disasm_0400.txt`), **[V-live]** measured from the golden traces
(`tests/data/atari_trace_*.json`, produced by `tools/atari_trace.py`), **[H]**
hypothesis/assumption. Run the validators with plain Python on the host — no
emulator needed.

| Subsystem | Model | Validator | Status |
|---|---|---|---|
| RNG (POKEY $D20A) + target spawn/progression | `tools/rng_model.py`, `tools/spawn_model.py` | `tools/spawn_validate.py` | **done, 100% on all 11 goldens (exit 0)**; lead re-ran the validator twice (exit 0, identical output, 0 mismatches / 463,260 compared bytes) and spot-checked the three corrections |
| Shot lifecycle + collision + scoring | `tools/collision_model.py` | `tools/collision_validate.py` | **done, 100% on all 11 goldens (exit 0)**; 0 mismatches / 2,007,460 compared bytes across 9 windows, 122 collision events (48 hits + 74 records), hit-set and spawn-timeline cross-checks clean |
| Object movement + row scroll + display list | `tools/movement_model.py` | `tools/movement_validate.py` | **done, 100% on all 11 goldens (exit 0)**; 0 mismatches / 2,123,718 compared bytes across 7 windows (21,894 frames), plus the per-frame DISPLAY MODEL STATE dump for Stage 3 |
| Round/mode/timer/bonus/title flow | `tools/flow_model.py` | `tools/flow_validate.py` | **done, 100% on all 11 goldens (exit 0)**; 0 mismatches / 1,542,240 compared bytes (22,032 frames × 70 B), 48 hit events, 3 round-end decisions, 9 INIT episodes; validator run twice — identical output, exit 0 |
| Sound state (title music + in-play SFX) | `tools/sound_model.py` | `tools/sound_validate.py` | **done, 100% on all 11 goldens (exit 0)**; 0 mismatches / 88,284 compared bytes (`$3084/$3085/$30B2/$3012` × 22,071 frames); 122 boom events = 4b's collision events; POKEY write schedule report-only (step 6); run twice — identical output, exit 0 |

Lead review notes (2026-12-15): accepted. The three corrections (the `$14` cadence gate
does not throttle spawns; attract spawns demo targets; `$305A-$3079` explosion records are
indexed by shot slot) were spot-checked by the lead against `tools/atari_trace.py`'s model
use and the validator output; the 100% agreement figure is the validator's live output, not
a claim. **G3 decided by the user** (2026-12-15): an equivalent software generator on the
NES preserving the call-site odds is acceptable — no POKEY LFSR exactness needed. Also
accepted: the `$305A-$3062` window is left report-only for the collision sub-task (4b).

---

# RNG and spawn (Stage 1 step 4, sub-task a)

Scope: the four POKEY RANDOM ($D20A) call sites, the target spawn/progression
subsystem ($0B19/$0C00–$0CC4 spawn block, $0AD7–$0B17 movement/despawn loop,
$136D despawn, type bytes $3045–$3062, tables $15D4/$15DD/$15E7), and the
game-level RNG behaviour as observed in the goldens. Out of scope (other
sub-tasks): collision detection itself (hits are injected into the model from
the traces), shot lifecycle, sound, DL/screen rendering.

## 1. The four $D20A call sites

A whole-image byte scan finds **exactly four** `LDA $D20A` in the game
(`AD 0A D2`); no other operand form reads $D20A. All four are in the target
spawn path of the deferred VBI ($0965). **[V-stat]**

| # | addr | purpose | test at the site | outcomes | odds (uniform byte) |
|---|------|---------|------------------|---------|---------------------|
| S1 | `$0C0F` | spawn gate, per empty slot, before any type choice | `CMP #$FC` / `BCS` (`$0C12/$0C14`) | pass iff byte ≥ `$FC` (`$FC..$FF`) | 4/256 = **1/64** |
| S2 | `$0C1D` | target type (normal path; also slot-1 fallback when S3 bit7 clear) | `AND #$07` (`$0C20`); reject 0 (`$0C22`) and 7 (`$0C27/$0C29`) | type ∈ 1..6 | accept **6/8 = 3/4**; given accept, uniform 1..6 |
| S3 | `$0C30` | special slot-1 test (only when X==1, i.e. slot 1) | `BPL` (`$0C33`) | bit7=0 → fall back to S2; bit7=1 → special attempt: gated by (`$3087 & 3`)==0 (`$0C38/$0C3A`), then type := 7 fixed (`$0C5D`) — **no S2 read** | bit7 **1/2** |
| S4 | `$0C87` | direction sign for a type-7 target | `BPL` (`$0C8A`) | bit7=0 → keep table dir `$01`; bit7=1 → dir := `$FF` (`$0C8C/$0C8E`) | bit7 **1/2** |

Read consumption per spawn attempt (slot order 2→1→0, **at most one spawn per
VBI** — `$0CBE JMP $0CC7` leaves the loop) **[V-stat]**:

| situation | reads |
|---|---|
| slot occupied | 0 (BEQ at `$0C0A` not taken → next slot; no read) |
| empty, S1 gate fails | 1 |
| empty, gate passes, slot ≠ 1 | 2 (S1+S2; S2 may reject → no spawn) |
| empty slot 1, S3 bit7=0 | 3 (S1+S3+S2) |
| empty slot 1, S3 bit7=1, (`$3087`&3)≠0 | 2 (no spawn, no S2) |
| empty slot 1, S3 bit7=1, (`$3087`&3)==0 | 2 (type 7 forced) |
| any type-7 spawn | +1 (S4) |

Per-empty-slot-VBI spawn probability (uniform byte source), with
g = P((`$3087`&3)==0): slots 0/2 = (1/64)·(3/4) = **3/256 ≈ 1.17%**;
slot 1 = (1/64)·(½·¾ + ½·g) → g=¼ ⇒ 1/128, g=1 ⇒ 1/64, g=0 ⇒ 3/256.
**[V-stat derivation]** Observed golden ratios land in the 1/64..1/175 band
per empty-slot-frame depending on scenario mix and sample size (validator
prints them); consistent given Poisson noise and the slot-1 halving.
**[V-live]**

## 2. The `$14` cadence gate does NOT gate spawning (correction)

The gate at `$0B19-$0B33` reads `$04CE` (level): ADMIRAL (`$04CE==0`) tests
(`$14 & 3`) | `$04C6`, ENSIGN tests (`$14 & 7`) | `$04C6`; `BEQ $0B36` on
zero. **On gate failure the code `JMP $0C00` — directly into the spawn
attempts** (`$0B27`, `$0B33`). The gate only selects the `$0B36-$0BFB`
presentation block (three `$1277` row-scroll updates, the `$307A` bit0
toggle, the `$307B` demo-scroll phase with events at `$10`/`$02`/`$FF`,
`$30B0`/`$30B1`, and the `$CA-$CD` rank-row pointers). **[V-stat]**

Consequences, all confirmed by the goldens:

* Spawn attempts execute on **every VBI that reaches `$0C00`** — in play and
  in attract alike; the only spawn throttle is the S1 `>= $FC` gate.
  **[V-stat + V-live]** Spawn frames lie on no fixed frame-index grid
  (all mod-4 residues occur; e.g. play_idle spawns at f59/79/172/288/398).
* In attract (`$04C6=1`) the ORA makes the gate result never zero, so the
  presentation block never runs there, but spawning proceeds every frame
  (33 spawns in the 4,400-frame `attract_timeout`, demo targets alive at
  record frame 0). This **corrects** `PORTING_PLAN.md` §2.3 and
  `docs/atari_states.md` §2.4 ("targets don't spawn in attract") — the
  attract demo *is* the live spawn system. **[V-live]**
* The presentation cadence *is* strict on the recorded-frame grid: frames
  where `$307B` decremented (gate-pass frames) are **≡ 2 (mod 4)** in every
  scenario that has them (play_idle 51/51, play_move 76/76, p2_fire 76/76,
  round_idle_expiry 743/743, bonus 973/974, play_fire 89/89; the few
  non-conforming changes are INIT reloads of `$307B` to `$9F`).
  **[V-live]** ADMIRAL ⇒ period 4; the ENSIGN (`& 7`) variant is never
  exercised by a golden (no OPTION press during play) → **[V-stat] only**.
* `start_during_play` shows the same structure shifted by exactly one frame
  (drift at f197 instead of f198; gate-pass frames ≡ 1 mod 4) — its boot
  timeline carries the documented ±1-frame first-boot jitter class. Both
  probes agree under that shift. **[V-live]**

## 3. `$14` — the frame counter

* **No writer exists in the image**: a byte scan of `$0400-$3BFF` finds no
  `INC/DEC/STA/RMW $14` (only reads). The only `STA $14` is at `$19ED`, in
  the unreachable legacy region. **[V-stat]**
* Behaviour is a free-running 8-bit counter, **+1 per displayed frame**:
  boat drift (`$11BE`: drift iff `$14 & $FF == 0`) fires at frames
  198+256k with **zero slip over 6,004 recorded frames** (23 consecutive
  exactly-256-frame intervals in `round_idle_expiry`). **[V-live]**
* It is **not reset by INIT/re-init**: drift phase spans the attract re-init
  at f3554 of `attract_timeout` (3526 → 3782 = 256). **[V-live]**
* The foreground frame-sync (`$0788 LDA $14 / $078A CMP $14 / BEQ`) and the
  title-music pace (`$086A LDY $14 / INY×2 / CPY $14 / BNE`) both wait for
  it to change — it is the OS-side frame pulse. **[V-stat]**
* Writer: outside the game image (Atari OS interrupt/VBI bookkeeping).
  **[H]** — not identifiable from the image; behaviourally it is exactly a
  per-frame 8-bit counter, which is all the model needs.
* **Port mapping:** the NES port's own frame counter replaces `$14`. Its
  absolute phase at game start is irrelevant to gameplay (only the mod-4/8
  presentation cadence matters, and that is phase-locked to the counter
  itself). The spawn system does not read `$14` at all (see §2).

## 4. Target state and per-frame dynamics

Region `$3045-$3062` (30 bytes; `blk` offsets 0x45-0x62 in the traces).
Layout **[V-stat]**, s = slot 0..2:

| offset | field | set by |
|---|---|---|
| `$3045+s` | occ (0 empty / 1 live) | spawn `INC` `$0C65`; despawn clears `$0B0A`/`$138E` |
| `$3048+s` | type (1-7 live; 8/9/$A exploding; 0 empty) | spawn `$0C62`; hit `$0D62`=8; explosion `INC` `$0DE2`; clears `$0B13`/`$1391` |
| `$304B+s` | aux (move-phase counter) | spawn 0 `$0C74`; movement loop |
| `$304E+s` | e4e = TYPE_DELAY[type] | spawn `$0C6C` (table `$15DD`) |
| `$3051+s` | dir (`$01`/`$FF`; 0 when hit/empty) | spawn `$0C7D` (table `$15E7`); sign flip `$0C8E`; hit `$0D39`=0 |
| `$3054+s` | ctr (move-frame counter) | spawn 0 `$0C77`; +1 per move frame; despawn ≥ `$C0` |
| `$3057+s` | timer (explosion) | hit `$0D34`=8; explosion loop; **not cleared by spawn** (residual!) |
| `$305A..$3062` | explosion-record area — **not target state** (see §8) | collision/blit subsystem |

Tables (re-read from the image by the validator as a self-check every run)
**[V-stat]**:

* `$15DD` TYPE_DELAY = `00 01 01 01 01 00 00 01` (types 5/6 move every frame;
  1/2/3/4/7 every 2nd frame)
* `$15E7` TYPE_DIR = `00 FF 01 FF 01 FF 01 01`
* `$15D4` row offsets = `0A 10 16 1C 22 28 32 32` (DL patching only)

VBI ordering (addresses `[V-stat]`), modelled in this order:

1. `$30A5` countdown (`$0A0C-$0A28`; at 0 it restores DL bytes `$054C-$054F`
   — outside the region).
2. Movement/despawn loop, slots 2→0 (`$0AD7-$0B17`): per occupied slot —
   `aux==0` → `aux←e4e`, row-scroll step (`$1277`, X=dir), `ctr++`; if
   `ctr ≥ $C0` (192) → **natural despawn** (clears occ/type/dir/ctr; keeps
   aux/e4e/timer). `aux≠0` → `aux--` only.
3. Cadence gate + presentation block (§2; no effect on `$3045-$3062`).
4. Spawn attempts (`$0C00-$0CBE`, §1 rules). Spawn initialisation
   (`$0C5F-$0C8E`): occ=1, type, e4e=TYPE_DELAY, aux=0, ctr=0,
   dir=TYPE_DIR; type 7 → S4 sign read (dir `$FF` if bit7); type 7 in play
   mode → `$30A5 := $20` + DL writes `$054C-$054F := 44 E6 26 84` (outside
   the region). **Timer is not cleared — residuals persist across
   occupants** [V-stat, confirmed per-field by the validation below].
5. Collision scan (`$0CC7-$0D76`) — separate subsystem; the validator
   injects its target-side effects (hit: type=8, dir=0, timer=8) via the
   model's `hit_probe` hook.
6. Explosion timers (`$0DC6-$0DFB`, slots 0..2; the X=3 iteration reads
   `$304B` (aux, always <8) and is a guaranteed no-op): for type ≥ 8 —
   timer==8 → `$139E` glyph refresh (display only); `timer--`; at 0:
   `type++`; at `$0B` → **explosion despawn** via `$136D` (clears
   occ/type/dir + `$3008` scroll; keeps aux/e4e/ctr); else `timer := 8`.
   Type-7 spawn sign read happens here too (step 4 in code order is the
   spawn; the S4 read is part of it).

Derived lifetimes (both confirmed byte-exact in the goldens):

* Un-hit target, e4e=1 (types 1/2/3/4/7): moves every 2nd frame → despawns
  2·192 = **384 frames** after spawn. e4e=0 (types 5/6): every frame →
  **192 frames**. **[V-stat + V-live]**
* Hit target: type 8 at hit frame (timer samples 7 same VBI), 9 at **+7**,
  `$A` at **+15**, despawn at **+23** — matching `docs/atari_states.md`
  §2.2/§6 exactly. **[V-live]** (48 injected hits across the goldens, all
  reproduced with zero mismatches.)

## 5. Special slot-1 target (type 7)

* Only slot 1 (X==1) reaches the S3 path (`$0C19 CPX #$01 / BEQ $0C30`).
  The normal path rejects type 7 for every slot (`$0C27/$0C29`). **[V-stat]**
* Spawn conditions: S1 pass, S3 bit7 set, and (`$3087` & 3)==0. `$3087` is
  BCD seconds remaining; in play it counts down from `$99`, so the gate opens
  when seconds ≡ 0 (mod 4). In attract `$3087` is pinned `$99` (&3 = 1) →
  **special target impossible in normal attract**; after a round's natural
  expiry (`$3087 = $00`, &3 = 0) it becomes possible again in attract. **[V-stat]**
* Observed type-7 spawns: play_fire f361, round_idle_expiry f1151/f3596/
  f4200, bonus f1318/f3693/f6120 — **all slot 1**, all with (`$3087`prev)&3
  == 0, and `$30A5 = $20` on the spawn frame in play mode. **[V-live]**
* `$30A5` counts down 32→0 over the following frames (VBI `$0A0C-$0A18`);
  at 0 the DL row is restored (`$054C-$054F := 42 96 26 82`). The countdown
  is outside the compared region but was sampled as a secondary observation.
* During the special target's life the game plays its channel-4 pure tone
  (sound subsystem — out of scope here, see `docs/atari_disasm_0400.txt`
  `$14A7` DLI chain plan note).

## 6. RNG behaviour as observed in the goldens

* **The exact `$D20A` byte values are not recoverable from the golden
  traces** — POKEY registers are not captured (and `$D20A` is a transient
  read, not latched RAM). What the traces pin down: the *decision structure*
  (which call sites fire, in which order — the model consumes reads exactly
  as the disassembly orders them, and the validator's driver raises on any
  deviation; zero deviations across 11 scenarios), and the *outcomes*
  (spawn gate pass/fail per empty slot per frame is forced by the observed
  occupancy transitions; type values are read off `$3048+s`; the S3/S4 bits
  are inferred from slot/type/dir). **[V-live]**
* Totals across the 11 goldens (22,071 recorded frames): **19,368 reads** —
  19,131 gate (S1), 176 type (S2), 54 special (S3), 7 sign (S4) — producing
  **183 spawn events** (types 1-6 normal; 7 seven times, all slot 1) and 48
  collision hits. Gate-read counts are exactly determined by occupancy; the
  S2/S3/S4 counts are lower bounds (a gate-pass followed by a type reject is
  observationally identical to a gate fail; the validator uses the minimal
  consistent assignment and says so per frame).
* Spawn/attempt ratios observed: 0.0021-0.0181 depending on scenario mix
  (validator prints per scenario); the model's compound odds predict the
  0.008-0.012 band for typical slot mixes. **[V-live]**
* POKEY RNG determinism per fresh boot (hit frames identical across servers,
  `docs/atari_states.md` §10) means one boot ⇒ one fixed read sequence; the
  model does not need to know it — see G3 below.

## 7. POKEY RANDOM hardware facts and model assumptions

Facts (Altirra Hardware Reference Manual, POKEY chapter — virtualdub.com PDF;
game-side facts from the image):

* `$D20A` returns the top 8 bits of a noise-generator LFSR, 9 or 17 bits wide
  per AUDCTL (`$D208`) bit 7. **This game zeroes AUDCTL at init (`$062D STA
  $D208` with A=0) and never writes it again** (whole-image scan) → 17-bit
  mode all session. **[V-stat]**
* 17-bit mode polynomial per the manual: `1 + x^12 + x^17`; the register
  shifts right **one bit per machine cycle** (1.79 MHz NTSC); the manual
  notes `$D20A` reads are inverted w.r.t. the internal register state.
* Consequence: the byte returned by any read is a function of the total cycle
  count since reset. Reproducing Altirra's exact sequence would require a
  cycle-exact emulation of the whole game (VBI lengths, DLI placement, input
  timing, music loops) — out of scope, and unnecessary per the G3 decision
  (§9).

Assumptions recorded **[H]** (all in `tools/rng_model.py`):

* **A1** exact tap ordering/bit mapping of the right-shift reference
  implementation (`Pokey17Lfsr`; polynomial from the manual, ordering is our
  reconstruction).
* **A2** Altirra's power-on initial state of the LFSR.
* **A3** number of shifts elapsed before the game's first read (phase).
* The `UniformSource` class encodes the *odds-preserving* semantics only —
  which is exactly what G3 requires (§9); `ObservedSource`/`LfsrSource`
  share the same call-site protocol so the state machine is source-agnostic.

## 8. Correction: the `$305A-$3079` explosion-record layout

`docs/atari_states.md` §9.6 describes the explosion-record bytes as
"`$305D-$305F/$3065-$3067/$306D-$306F/$3075-$3077` (Y=3-5)". The actual
layout **[V-stat]**: the playfield-explosion path saves the bucket Y, then
**reloads Y with the shot slot** (`$0CFF STY $30AC` / `$0D02 LDY $30AA`)
before writing `$305A+slot / $3062+slot / $306A+slot / $3072+slot` — four
contiguous 8-byte field arrays indexed by shot slot 0-7 — and the blit
end-of-life path clears `$305A+slot / $3062+slot` (`$133C/$133F`,
X=0..7). Evidence: the goldens write `$305B/$305C/$305D/$305E/$305F`
(record fields of shot slots 1-5) in the fire scenarios; the states-doc
window simply never had shots in those slots. **These bytes belong to the
shot/explosion (collision) subsystem, not to target spawn/progression**;
`spawn_validate.py` therefore splits the `$3045-$3062` window: RANGE_A
`$3045-$3059` (21 bytes/slot-set, compared byte-exact) and RANGE_B
`$305A-$3062` (9 bytes, report-only, hard zero-check in no-fire scenarios —
passes everywhere).

## 9. Gate G3 — POKEY RANDOM exactness policy (decided)

**Decision (user, via lead, 2026-12-15): exact POKEY sequence reproduction is
NOT required. An equivalent software generator on the NES that preserves the
call-site odds/decisions is acceptable.** This closes G3 in favour of the
"equivalent generator" option. Implications:

1. The NES port implements the four call-site semantics (S1-S4 above) with a
   local PRNG; no POKEY hardware emulation, no cycle-exact timing, no attempt
   to reproduce Altirra's byte stream (which is itself an artifact of
   cycle-exact emulation, not a game invariant).
2. The gameplay-visible distribution is preserved exactly: gate 1/64 per
   empty slot per VBI; type uniform 1..6 with 25% rejection; special-bit and
   sign-bit 50/50; slot-1 halving falls out of the composition. Spawn pacing,
   target-type mix and special-target frequency therefore match the original
   in distribution — the only difference is *which* concrete target appears
   at a given moment, which no player can compare against the original anyway
   (the original sequence depends on power-on cycle phase).
3. Determinism requirements that *do* carry over: the generator must be
   seedable/resettable per round (the original is deterministic per fresh
   boot), and the call-site structure (read order/consumption per §1) must be
   kept if future bit-level Atari-vs-port comparisons are ever wanted.
4. `tools/rng_model.py` keeps the structural LFSR reference (`Pokey17Lfsr`)
   for research/TAS use, clearly marked with assumptions A1-A3; it is not
   needed for the port.

## 10. Validation

`tools/spawn_validate.py` (host-only, deterministic, no emulator) reconstructs
each golden's `blk`/`os` regions (compact-diff format, same algorithm as
`atari_trace.py`'s `region_history()`), initialises `SpawnModel` from the
trace's frame-0 target bytes (boot-time target init predates the recording —
documented scope exclusion), and runs the model frame-by-frame with the
trace's own inputs (`$04C6`, `$04CE`, `$3087` from the *previous* frame's
sample — the VBI timer block runs after the spawn phase), console-hold
VBI-skip windows derived from `meta.input_timeline` (SELECT/OPTION latency
+3, START immediate — calibrated on the goldens), the trace-derived RNG
oracle (§6), and collision-hit injection. External block clears (game start,
mid-game restart, attract re-init) are detected by the all-zero-window rule
and logged. Exit 0 iff zero RANGE_A mismatches and zero legality violations
across all scenarios.

Actual output (2026-12-15, `python tools/spawn_validate.py`, exit 0; two
consecutive runs byte-identical):

```text
table self-check ($15DD/$15E7/$15D4 vs image): OK

scenario                     frames  bytesA  mism spawn  hit reset frozen  leg  rangeB nz  verdict
--------------------------------------------------------------------------------------------------------------
title_attract                   400     8379     0     3    0     0      0    0          -  PASS
title_option                    400     8379     0     1    0     0     22    0          -  PASS
title_select                    400     8379     0     3    0     0     22    0          -  PASS
play_idle                       413     8652     0     5    0     0      3    0          -  PASS
play_fire                       713    14952     0     5    1     0      3    0        18f  PASS
    (hits injected from trace: 1 — collision subsystem events, explosion lifecycle validated)
play_move                       613    12852     0     6    0     0      3    0          -  PASS
p2_fire                         641    13440     0     8    3     1     26    0        15f  PASS
    (hits injected from trace: 3 — collision subsystem events, explosion lifecycle validated)
    reset f28: external block clear (INIT)
attract_timeout                4400    92379     0    30    0     1      0    0          -  PASS
    reset f3554: external block clear (INIT)
round_idle_expiry              6004   126063     0    44    0     0      3    0          -  PASS
bonus_two_player_highscore     7855   164934     0    75    44    2     30    0       455f  PASS
    (hits injected from trace: 44 — collision subsystem events, explosion lifecycle validated)
    reset f28: external block clear (INIT)
    reset f7818: external block clear (INIT)
start_during_play               232     4851     0     3    0     2      3    0          -  PASS
    reset f1: external block clear (INIT)
    reset f188: external block clear (INIT)
--------------------------------------------------------------------------------------------------------------
TOTAL: 463260 RANGE_A bytes compared ($3045-$3059), 0 mismatches, 0 violations -> agreement 100.0000%
RANGE_B ($305A-$3062, explosion-record area) is report-only: it belongs to the shot/explosion (collision) subsystem.
threshold: exit 0 iff mismatches == 0 and violations == 0 (100% of compared bytes; scope exclusions in docs/atari_models.md)
```

Descriptive statistics printed by the validator (per scenario): RNG read
totals, empty-slot-VBI attempts, spawn/attempt ratio, `$307B` cadence probe
(gate-pass frame counts and mod-4 phases), type-7 spawn list. Highlights:
cadence-gate phases ≡2 (mod 4) in all play scenarios (≡1 for
`start_during_play`, its 1-frame-shifted boot); zero same-frame
despawn+respawn events occurred (the model's branch for them is
defensive-only); 6 external-clear resets detected, all matching documented
INIT events.

Agreement interpretation: **100.0000% of the 463,260 compared RANGE_A bytes
(the complete spawn/progression state `$3045-$3059` × 22,060 frames) across
all 11 golden scenarios**, with every spawn decision, despawn frame, movement
phase, hit-explosion step (+7/+15/+23) and residual-byte case reproduced.
The remaining 9 window bytes per frame (RANGE_B) belong to the collision/
explosion subsystem and are reported, with the no-fire zero-check passing
everywhere.

Residual scope exclusions (stated, not hidden):

* Boot-time target initialisation before frame 0 (model initialises from the
  trace's frame-0 image).
* Exact `$D20A` byte values (not captured; decisions validated structurally —
  §6/§7, G3 decision §9).
* `$14`'s writer (external; behaviour modelled exactly — §3).
* Presentation-block effects outside the compared window (`$307A/$307B/
  $30B0/$30B1/$CA-$CD`, DL bytes `$051F+`, `$054C-$054F`): modelled in
  `spawn_model.py` for completeness but not part of the pass/fail comparison.
* ENSIGN cadence (`& 7`): never exercised by a golden (no in-play OPTION
  press) — [V-stat] only.

## 11. Files and reproduction

* `tools/rng_model.py` — call-site semantics, odds table, `Pokey17Lfsr`
  reference (assumptions A1-A3), `UniformSource`/`ObservedSource`/`LfsrSource`.
* `tools/spawn_model.py` — `SpawnModel` VBI state machine (§4 ordering),
  tables with image self-check, residual-accurate clear sets.
* `tools/spawn_validate.py` — golden-trace validator (this section).
* Run: `python tools/spawn_validate.py` (add `--scenario name[,name...]` to
  subset). Exit 0 = pass. No emulator, no network, deterministic.

Open items handed forward: sound channel-4 special-target tone; DL/screen
rendering of target rows (needs the `$15D4`/`$2512` template data + `$1277`
scroll effects). The collision/shot subsystem model handed forward by 4a is
delivered in the next section (sub-task b).

---

# Collision and scoring (Stage 1 step 4, sub-task b)

Scope: the shot lifecycle and the collision/scoring subsystem of the deferred
VBI — the shot slots `$3023-$3032`, the reload/ammo/cooldown bytes
`$303F-$3044`, the collision scan `$0CC7-$0D76`, the hit bookkeeping (target
type/dir/timer, BCD score `$04C0-$04C5`), the playfield-explosion records
`$305A-$3079` with their blit/end-of-life loop `$0D7E-$0DC3` + `$12E3`, and
the two SFX counters `$3084`/`$3085`. Model `tools/collision_model.py`,
validator `tools/collision_validate.py`.

Out of scope (other sub-tasks/tasks): the hardware collision *latch values*
(fed in from the traces — §10), target spawn/progression (4a, reused
unchanged through its `hit_probe` contract), DL/screen rendering of the
explosion glyphs, sound generation, and round/mode management (the INIT /
restart / round-end transitions are *detected and re-synchronised*, not
modelled — §10).

## 1. Byte map [V-stat]

Every address below is a write or read site in `docs/atari_disasm_0400.txt`.

| Bytes | Meaning | Written / read by |
|---|---|---|
| `$3023-$302A` | shot life, slots 0-7 | fire `$0E96`, decay `$0EBA`, scan-consume `$0D6D`, decay-clear `$0EDD` |
| `$302B-$3032` | shot X, slots 0-7 | fire `$0E91`, scan-consume `$0D6A`, decay-clear `$0EE0`, round-end `$113C`/`$1164` |
| `$3013-$301A` | life shadow the scan reads | `$0AA7` / `$0A54` (two 4-byte halves, index `$3007`) |
| `$303F`/`$3040` | reload lock (P0/P1) | set `$98` `$0E7F`, dec `$0E60` |
| `$3041`/`$3042` | magazine ammo (P0/P1) | `$0E70-$0E78` (`(ammo-1) & 3`) |
| `$3043`/`$3044` | fire cooldown (P0/P1) | set `$20` `$0E6D`, dec `$0E55` |
| `$305A-$3061` | explosion-record pointer low | `$0D0E` |
| `$3062-$3069` | explosion-record pointer high | `$0D16` |
| `$306A-$3071` | explosion bucket (Y) | `$0D1C` |
| `$3072-$3079` | explosion lifetime | set `$10` `$0D21`, dec `$12E8` |
| `$3084`/`$3085` | shot / explosion SFX counters | set `$1F` `$0E9B` / `$20` `$0D75`, dec `$0EE9-$0F18` |
| `$3095-$309C` | collision latch (**hardware input**) | `$09BD` = copy of `$D000-$D007`; cleared by HITCLR `$09C3` |
| `$04C0-$04C5` | score, BCD, interleaved P0/P1 | hit adds `$0D54`/`$0D5C`; INIT clear `$061C` |
| `$30A8`/`$30A9` | player "qualified" flags | INIT `$066C` (=1), round-end `$10B4`/`$10C9` |
| `$308D`/`$308E` | boat X per player (fire source) | INIT `$06BC`/`$06C3` (`$60`/`$A0`) |

Slot ↔ player: the fire path computes `slot = $1F8F[(player << 2) + ammo]`
(`$1F8F` is the identity over 0-7 [V-stat]), so player 0 owns slots 0-3 and
player 1 slots 4-7. The score byte for a hit is `$04C2 + (slot >> 2)` (low)
and `$04C0 + (slot >> 2)` (high) [V-stat `$0D3F-$0D5C`].

## 2. Shot ↔ GTIA mapping [V-stat]

The eight shot slots are drawn as four missiles and four players, which is why
one 8-byte latch covers all of them:

* P0 shots (slots 0-3, `$302B-$302E`) are written to **HPOSM0-3** (`$D004-
  $D007`) by the `$0A2C` loop → drawn as missiles M0-M3 → their playfield
  collisions read back at `$D000-$D003` (M0PF-M3PF) → latch bytes 0-3.
* P1 shots (slots 4-7, `$302F-$3032`) are written to **HPOSP0-3** (`$D000-
  $D003`) by the DLI band at `$1462-$147A` → drawn as players P0-P3 → their
  collisions read back at `$D004-$D007` (P0PF-P3PF) → latch bytes 4-7.
* The boat itself is written to HPOSP0-3 by `$0994-$099B` (from `$303B-
  $303E`); the P1 shots reuse those players at a different raster line via the
  VCOUNT-triggered DLI (`$145C` writes `$D017`).

Register semantics [Altirra Hardware Reference Manual, GTIA]: `$D000-$D003`
write HPOSP0-3 / read M0PF-M3PF; `$D004-$D007` write HPOSM0-3 / read P0PF-
P3PF; `$D01E` = HITCLR. The game copies `$D000-$D007` into `$3095-$309C` at
`$09B8-$09BD` and clears the latches at `$09C3` — i.e. the scan sees the
collisions of the *previous* displayed frame.

## 3. Fire path `$0E40-$0EAB` [V-stat]

Gated on `$04C6 == 0` (play mode). Per player X (`$04C7` down to 0):

1. `$30A8+X == 0` → skip (player not qualified);
2. `$3043+X != 0` → decrement, skip (cooldown);
3. `$303F+X != 0` → decrement, skip (reload lock);
4. `$0284+X != 0` → skip (button up);
5. else: `$3043+X := $20`; `ammo := (ammo - 1) & 3`; if `ammo == 0` then
   `$303F+X := $98`; `slot := $1F8F[(X << 2) + ammo]`; `$302B+slot := $308D+X`
   (boat X); `$3023+slot := $AC`; `$3084 := $1F`; if `ammo == 3` then
   `$3093+X := 1` (write-only scratch, never read [V-stat]).

Observed cadence [V-live]: with the button held, a shot every 33 frames
(`$20` cooldown + 1); after the 4th shot the `$98` (152) reload lock applies,
giving the 185-frame gap seen in `play_fire` (f112 → f297 = 32 + 152 + 1).

## 4. Decay `$0EAD-$0EE7` [V-stat]

Per slot: `life -= 2`; if `>= $90` stop; else `life += 1` and if the
*pre-increment* value was `>= $68` stop (note `$0EC7 CMP #$68` tests A, which
`INC` does not update — easy to get wrong); else if `$14 & 1` then `life += 1`;
if the result is `< $40` the shot dies (`life := 0`, `shotX := 0`). The outer
loop runs `$04CE + 1` times (`$04CE = 0` in all goldens → one pass [V-live]).

## 5. Collision scan `$0CC7-$0D76` [V-stat]

`X = 7 … 0`: skip when `latch[X] == 0`; `v := shadow[X] + 4` (the shot's
*previous-frame* life + 4 — the distance band it has reached); skip when
`v >= $9E` (too young); find the bucket `Y` = the largest index with
`v >= $1F5A[Y]` (`$40 $50 $60 $70 $80 $90`), else skip. Then:

* `Y < 3` → **hit path**: if `targets[Y].type >= 8` skip (already exploding);
  else mark the target hit (§6), consume the shot, `$3085 := $20`.
* `Y >= 3` → **record path**: requires `latch[X] & $08`; write the
  playfield-explosion record (§7), consume the shot, `$3085 := $20`.

Consumption = `$302B+X := 0`, `$3023+X := 0`, `$D004+X := 0` (the missile X
register). The bucket table and the `>= $9E` guard are read from `$1F5A`/
`$1F8F`-style tables and re-checked against the image by the validator.

## 6. Hit bookkeeping `$0D32-$0D75` [V-stat]

On a hit of target Y by shot slot X: `targets[Y].timer := 8` (`$3057+Y`),
`targets[Y].dir := 0` (`$3051+Y`), then the BCD score add
`SCORE_TABLE[type]` (`$11D5` = `00 01 01 03 03 05 05 10`) into
`$04C2 + (X >> 2)` with the carry into `$04C0 + (X >> 2)` (SED-mode ADC —
the carry is set only when the *result* exceeds `$99`, not on low-nibble
overflow), then `targets[Y].type := 8` (`$3048+Y`). The target mutation is
applied to the 4a `SpawnModel` slot objects through the `hit_probe` contract,
so the same-frame explosion-timer decrement (`$0DC6`, timer 8 → 7) happens
exactly as in the real VBI — the goldens show `timer = 7` on the hit frame
[V-live].

## 7. Explosion records and blit [V-stat]

Record path writes, indexed by **shot slot** (confirms the 4a §8 correction):
`$305A+slot` / `$3062+slot` = `$051F/$0520 + ($15D4[Y])` plus
`((shotX - $20) >> 2)` (16-bit add), `$306A+slot := Y`, `$3072+slot := $10`.
The blit loop `$0D7E-$0DC3` walks the slots high→low and, per non-empty
record, calls `$12E3` twice (±`$28` row step, chosen by `Y == 4`); `$12E3`
decrements `$3072+slot` and, at 0, clears `$305A/$3062+slot`. Two calls per
frame from `$10` ⇒ a record lives 8 frames [V-live: `$3072+slot = $0E` on the
write frame, cleared 8 frames later]. The glyph bytes written through `($C4)`
are display-only and not modelled.

## 8. SFX counters `$0EE9-$0F18` [V-stat]

`$3084` (set `$1F` on fire) and `$3085` (set `$20` on hit/record) decrement
only on frames where `$14 & 1`. The parity phase is not directly observable,
so the validator derives it from the frames where the goldens actually
decrement one of the two counters and then checks *all* observations agree
(they do, in every scenario [V-live]).

## 9. VBI ordering implemented [V-stat]

1. shadow copy `$3013 ← $3023` (`$0A8C` block, before the target movement);
2. target movement / spawn (4a `SpawnModel`);
3. **collision scan** `$0CC7` (runs at 4a's `hit_probe` point — after the
   spawn attempts `$0C00`, before the explosion timers `$0DC6`);
4. explosion blit / end-of-life `$0D7E` + `$12E3`;
5. explosion timers `$0DC6` (4a);
6. fire `$0E40`; 7. decay `$0EAD`; 8. SFX counters `$0EE9`.

Two VBI *early exits* skip the whole body and are honoured by the validator:
`$09B5` when `$3000 == 0` (game not started) and `$09E5` when the `$09D6`
START test fails (that path bumps `$3001`, which is written nowhere else
except the one-shot clear at `$077E` — so a change in `$3001` identifies it
exactly [V-stat]). The console-key wait at `$0A00` (jumps to the VBI tail
`$11D0`) is covered by 4a's `console_skip_windows`.

## 10. Validation

`tools/collision_validate.py` (host-only, deterministic, no emulator) drives
`SpawnModel` + `CollisionModel` frame by frame over all 11 goldens and
compares nine windows. Compared: shots `$3023-$3032`, guns `$303F-$3044`,
shadow `$3013-$301A`, score `$04C0-$04C5`, SFX `$3085`, targets `$3045-$3059`
(RANGE_A), records `$305A-$3062` (RANGE_B), records-tail `$3063-$3079`, SFX
`$3084`. Reported but *not* compared: `$3095-$309C` (hardware input, §11).
Two independent cross-checks run per scenario: the model's predicted hit set
vs the trace-detected hit set, and the model's predicted shot-spawn timeline
vs the golden's.

Actual output (2026-12-15, `python tools/collision_validate.py`, exit 0; two
consecutive runs byte-identical):

```text
table self-check (assets/atari/extracted/mem_0400_3BFF.bin): OK

scenario                   frames     shots      guns    shadow     score       sfx   targets      recs      rec2      sfx2  hits  NZlat
--------------------------------------------------------------------------------------------------------------------------------------------
title_attract                 400      0/6384     0/2394     0/3192     0/2394     0/ 399     0/8379     0/3591     0/9177     0/ 399     0      0
title_option                  400      0/6384     0/2394     0/3192     0/2394     0/ 399     0/8379     0/3591     0/9177     0/ 399     0      0
title_select                  400      0/6384     0/2394     0/3192     0/2394     0/ 399     0/8379     0/3591     0/9177     0/ 399     0      0
play_idle                     413      0/6592     0/2472     0/3296     0/2472     0/ 412     0/8652     0/3708     0/9476     0/ 412     0      0
play_fire                     713      0/11392    0/4272     0/5696     0/4272     0/ 712     0/14952    0/6408     0/16376    0/ 712     4     12
play_move                     613      0/9792     0/3672     0/4896     0/3672     0/ 612     0/12852    0/5508     0/14076    0/ 612     0      0
p2_fire                       641      0/10240    0/3840     0/5120     0/3840     0/ 640     0/13440    0/5760     0/14720    0/ 640     6      6
attract_timeout              4400      0/70384    0/26394    0/35192    0/26394    0/4399     0/92379    0/39591    0/101177   0/4399     0      0
round_idle_expiry            6004      0/96048    0/36018    0/48024    0/36018    0/6003     0/126063   0/54027    0/138069   0/6003     0      0
bonus_two_player_highscore   7855      0/125664   0/47124    0/62832    0/47124    0/7854     0/164934   0/70686    0/180642   0/7854   112    110
start_during_play             232      0/3696     0/1386     0/1848     0/1386     0/ 231     0/4851     0/2079     0/5313     0/ 231     0      0
--------------------------------------------------------------------------------------------------------------------------------------------
TOTAL                                 0/352960     0/132360   0/176480   0/132360   0/22060     0/463260   0/198540   0/507380   0/22060   122

compared bytes: 2007460; mismatches: 0; collision events: 122; scenarios with a
hit-set mismatch: 0; scenarios with a spawn-timeline mismatch: 0
```

122 collision events = 48 hits + 74 playfield records (play_fire 1+3, p2_fire
3+3, bonus 44+68). The 44 bonus hits reproduce every score digit change in
`$04C0-$04C5` (BCD, interleaved) with zero mismatches over the whole scenario.
External transitions detected and re-synchronised (round management, out of
scope): `p2_fire` f28 INIT; `attract_timeout` f3554 INIT; `bonus` f28 INIT,
f7771 SFX-clear + shot-X clear (round end → attract), f7818 INIT;
`start_during_play` f1 + f188 INIT.

Fire-button inputs: `p2_fire` and `bonus` carry fire bits in
`meta.input_timeline` (used as-is); `play_fire` and `start_during_play` do
not, so their button-down frames are derived from the observed shot spawns —
which is still a real check, because the model has to reproduce those frames
*and* the slot/ammo/lock sequencing that goes with them (all scenarios report
`model shot-spawn timeline ==` the golden's).

## 11. Scope exclusions (stated, not hidden)

* **`$3095-$309C` is an input, not a prediction.** The latch is a copy of GTIA
  `$D000-$D007` taken at `$09B8`; its values are produced by the display
  hardware from sprite/playfield overlap and are not derivable from RAM state.
  The validator feeds the traced bytes in, so everything *downstream* of the
  latch (bucket selection, hit vs record, consumption, score, records, SFX) is
  predicted and compared. This leaves `docs/atari_symbols.md` §13 Q4 (the
  readback semantics of `$3095-$309C`) as the only unresolved question, and it
  is a hardware question, not a model one.
* Round/mode management (INIT, round restart, the `$1056-$1173` round-end
  evaluation, the `$30A8/$30A9` qualification flags, the `$04C6` transitions)
  is *detected and re-synchronised*, not modelled — that is sub-task 4d. The
  re-sync points are printed per scenario so nothing is hidden.
* Boot-time state before frame 0 (the models initialise from the trace's
  frame-0 image), as in 4a.
* The `$14` frame-counter writer is external (4a §3); only its parity is used.
* Explosion *glyph* rendering through `($C4)` and the DL bytes `$051F/$0520`
  are display-side; the record *pointers* are compared because they are RAM
  state, but the DL bytes themselves belong to the rendering sub-task.
* `$3093/$3094` (the write-only scratch the fire path sets) are not compared —
  nothing reads them [V-stat].

---

Lead verification (2026-12-15, step 4b): the validator was re-run by the lead twice on the
host - exit 0, byte-identical output, **0 mismatches over 2,007,460 compared bytes** (9
windows x 11 scenarios), 122 collision events (48 hits + 74 records), hit-set and
shot-spawn-timeline mismatch counts 0. Accepted. The hardware-input point is noted:
`$3095-$309C` is the GTIA collision-latch readback fed into the model from the traces, not
predicted - for the NES port it becomes a software collision derived from the same shapes
and positions (see `PORTING_PLAN.md` 2.4); leave solving the Atari latch source [H].

---

# Object movement and row scrolling (Stage 1 step 4, sub-task c)

Scope: the per-frame motion of everything that scrolls — the eight HSCROL
row-pairs and their LMS pointers, the display-list bytes they live in, the boat
drift, the two player boats and the shot-X bytes that feed the PMG position
copies — plus the deferred-VBI ordering that produces them. Out of scope (other
sub-tasks): the spawn RNG and target progression (4a), collision/scoring (4b),
round/mode management (4d) and the rendering itself (Stage 3). Target hits,
spawns and fires are *injected* from the traces, exactly as 4a/4b do.

Models `tools/movement_model.py` (`MovementModel`), validator
`tools/movement_validate.py`. Host-only, deterministic, no emulator.

## 1. The scroll helper `$1277` [V-stat]

One row's fine scroll. `Y` selects the row (counter `$3008+Y`, DL offsets
`$15D4+Y`); `X` is the direction byte:

| `X` | counter `$3008+Y` | effect on the row's two 16-bit LMS pointers |
|---|---|---|
| `$01` | `!= 3` → `+1`; `== 3` → `0` | on the 3→0 wrap: both pointers **−1** |
| `$FF` | `!= 0` → `−1`; `== 0` → `3` | on the 0→3 wrap: both pointers **+1** |
| other | unchanged | none (the routine returns untouched) |

The pointers are the 16-bit values at DL offset `o` and `o+3` (`$15D4+Y` gives
`o`); the borrow propagates through the high byte (`DEC low / BNE / DEC high`).
A row-pair is two screen rows, hence two DL entries three bytes apart.
Counters take all four values 0-3 [V-live]; the wrap moves the pointer by one
byte, i.e. one coarse step of four logical pixels [V-stat + FEASIBILITY §2].

## 2. Row map, HSCROL counters and CHBASE [V-stat]

Screen geometry: 27 rows of 8 lines. Rows 0-2 blank, 3-6 mode 4 without HSCROL,
7-18 mode 4 with HSCROL, 19-20 mode 2 text, 21-24 mode 4 with HSCROL, 25-26
mode 2 text. The eight HSCROL row-pairs and their counter indices:

| rows | object | counter `$3008+n` | CHBASE |
|---|---|---|---|
| 7-8 | target 0 / title row | 0 | `$38` |
| 9-10 | target 1 / title row | 1 | `$38` |
| 11-12 | target 2 / title row | 2 | `$38` |
| 13-14 | background wave 0 | 3 | `$38` |
| 15-16 | background wave 1 | 4 | `$38` |
| 17-18 | background wave 2 | 5 | `$38` |
| 21-22 | player 0 | 7 | `$38` |
| 23-24 | player 1 | 8 | `$38` |

Counter 6 (`$300E`) is never written by the DLI chain [V-stat]. CHBASE is `$38`
everywhere except rows 19-20 and 25-26 (`$20`, the mode-2 text rows), which the
DLI chain switches at `$0549`/`$0559` and restores at `$054F`.

The table above is the *static* DL geometry. A frame can patch to another DL
page: in the title attract frames, live `$0500` bytes make rows 13-18 mode 2
even though this recorded row table says mode 4. Decode tools must therefore
take each row's mode from the captured live DL, while keeping this table's
HSCROL index mapping. The mode-4 raster rule is glyph-based, not raw colour
indices: `glyph = screen_code & $7F`; the glyph byte at
`$3800 + glyph*8 + line` has four MSB-first 2-bit indices (0=BK, 1=PF0,
2=PF1, 3=PF2), each drawn as two physical pixels; screen bit 7 reverses the
index (`ci = 3-ci`). HSCROL contributes `2 * counter` physical pixels.
[V-capture: this decodes the golden title's hills, mode-2 text rows and HUD;
see `docs/STAGE7_REPORT.md` §13. The boats/subs/clouds are *not* decoded —
they are outside these rows, see §14 there.]

**Mode-2 text rows [V-live, 2026-12-16].** A text row stores its 40 character
codes *once* at the LMS; all 8 scanlines of the row re-read that same line
(and its glyph row `ly`), not eight advancing lines. Glyphs come from the
`$2000` charset, bit 7 leftmost; code bit 7 inverts; the lit pixel takes the
text colour (PF1 band value), unlit takes BK. Verified bit-exact against an
Altirra render of the same memory (`tools/analyse_display.py`, mode-2 branch).

**Picture-row colour palettes [V-live, 2026-12-16].** The glyph *shape* rule
above holds, but the four 2-bit values of a picture row do not map through the
plain `BK/PF0/PF1/PF2` registers of that scanline: measured on the live
capture, e.g. row 4 value 0 is the hill green and row 3 value 2 is the cloud
grey. `tools/analyse_display.py` carries the calibrated per-row table
(`M4PAL`, rows 3-12 and 21-24) plus measured `CMAP` entries (cloud/cap grey
`#CDC6D2`, sun `#FFEA8F`, hull greys/browns). The DLI band schedule used by
the decoder (`BAND_EVENTS`) is likewise the measured one (rows ≤17 `$36`,
18-25 `$38`, 26-31 `$3A`, 32-45 `$3C`, 46-83 `$94`, 84-130 `$96`, ≥131 `$98`).

## 3. DLI schedule [V-stat + V-live]

Thirteen events; the handler addresses and effects are from the disassembly, the
raster lines and register sources are the measured table
`tests/data/atari_raster_events.json` (`events`):

| # | handler | line | effect |
|---|---|---|---|
| 0 | `$13F0` | 24 | COLBK ← `$1F73` |
| 1 | `$140C` | 32 | COLBK ← `$1F74` |
| 2 | `$1428` | 40 | COLPM0-3 ← `$1F6A`, COLBK ← `$1F75` |
| 3 | `$1453` | 48 | HSCROL ← `$3008[0]`; HPOSP0-3 ← `$302F`; colours |
| 4 | `$14A7` | 72 | HSCROL ← `$3008[1]` |
| 5 | `$153F` | 88 | HSCROL ← `$3008[2]`, COLBK ← `$15B3` |
| 6 | `$14A7` | 104 | HSCROL ← `$3008[3]` |
| 7 | `$14A7` | 120 | HSCROL ← `$3008[4]` |
| 8 | `$1573` | 136 | HSCROL ← `$3008[5]`, COLBK/COLPF2 ← `$15B4` |
| 9 | `$14EB` | 152 | CHBASE ← immediate; HSCROL ← `$300F` (player 0) |
| 10 | `$1505` | 168 | CHBASE ← immediate; COLPF2 ← `$1F70`, COLPF1 ← `$15B6` |
| 11 | `$14A7` | 184 | HSCROL ← `$3008[8]` (player 1) |
| 12 | `$1522` | 200 | CHBASE ← immediate; COLPF2 ← `$15B5`, COLPF1 ← `$15B7` |

The CHBASE immediates are `$20` at events 9 and 12 and `$38` at event 10, which
is what produces the per-row CHBASE column of §2.

## 4. Deferred-VBI order [V-stat]

`$09C6` attract page flip → `$0A0C` banner countdown → `$0AD7` target movement
→ `$0B19` cadence gate + `$0B36` presentation block → `$0C00` spawn (+`$0C91`
DL write) → `$0CC7` collision marking → `$0DC6` explosion timers → `$0DFD`
player movement → `$0E40` fire/decay → `$11BE` boat drift.

Two exit paths were found only by comparing model against trace:

* **Attract page flip lags one frame.** `$09C6` copies `$2500+Y → $053A+Y`
  (Y = `$11..0`) when `$04C6 != 0`, but the flag it reads is the one the
  foreground set while the *previous* frame ran. So the flip visible in frame N
  follows the mode of frame N−1, not of frame N [V-live: the play→attract
  transition frames of `attract_timeout` f3555/f5943 and `bonus` f7771/f7817].
* **`$D01F` bit 0 clear truncates the VBI.** `$09D6-$09E5`: when bit 0 is
  clear the handler increments `$3001`, clears `$04C6` and jumps out, so no
  gameplay update runs. `$3001` is written nowhere else except the INIT
  (`$077E`), so " `$3001` changed " identifies those frames [V-stat + V-live:
  `bonus` f7817].

## 5. Cadence gate and presentation block [V-stat]

`$0B19`: the presentation runs only when `(($14 & mask) | $04C6) == 0`, i.e.
mode 0 (`$04C6 == 0`) *and* `$14 & 3 == 0` (ADMIRAL, `$04CE == 0`) or
`$14 & 7 == 0` (ENSIGN, `$04CE != 0`). The block itself
(`$0B36-$0BFD`) scrolls rows 3/4/5 with `$FF`/`$01`/`$FF`, then
`$307A ^= 1`; if the new `$307A != 0` it decrements `$307B` and, at `$10`,
loads `$CA-$CD`, at `$02` sets `$30B1 = 1`, and at `$FF` resets
`$307B := $4F`, shuffles the DL and sets `$30B0 = 1`.

`$CA-$CD` (the title/bonus message pointers): `26 2D 76 2D` for ADMIRAL
(`$0B7A-$0B88`), `C6 2D 16 2E` for ENSIGN (`$0B67-$0B77`) [V-stat].

`$30B0`/`$30B1` are set by this block but **always read 0 in the post-VBI
sample**: the foreground loop consumes and clears them inside the same frame
[V-live: 0 in all 21,894 compared frames]. Only `$307A`/`$307B` are comparable.

## 6. Spawn / despawn display-list writes [V-stat]

`$0C91`: the delta is `$30` when the direction byte's bit 7 is clear, else
`$00`; both LMS pairs of the row become template + delta and `$3008,X = 0`.
Type 7 (the banner target) additionally writes `$054C-$054F = 44 E6 26 84` and
`$30A5 = $20`, but only while `$04C6 == 0`; when `$30A5` runs 1→0 the bytes
revert to `42 96 26 82` (`$0A0C-$0A2A`).

Natural despawn (counter ≥ `$C0`) clears occ/dir/counter/type and leaves the DL
alone; the explosion path (type 8→9→10→11) calls `$136D`, whose only caller is
`$0DEF`, and that *does* restore the DL from the template and reset
`$3008,Y = 0`.

## 7. Player movement, fire, boat drift [V-stat]

`$0E06`: X = −1 iff `(stick & 4) == 0 and px >= $38`; X = +1 iff
`(stick & 8) == 0 and px < $C8` — the right test always runs after the left, so
it wins when both apply. `$04C7 = 1` runs the loop twice (port 1 then port 0),
`= 0` once. Clamp range [ `$37`, `$C8` ] = [55, 200] [V-live].

`$0E82-$0E91`: the shot slot comes from `$1F8F[(player << 2) + ammo]`,
`shotx[slot] = px[player]` (`$308D` for player 0, `$308E` for player 1) and the
life is `$AC`. When a shot's life runs out below `$40` the decay loop clears the
life *and* the X byte together (`$0EDB-$0EE0`).

`$1130-$1154`: while `$30A6 != 0 and $30A8 == 0` (the round-over/results phase)
the player-0 shot-X bytes `$302B-$302E` and PMG `$D004-$D007` are cleared. The
condition implies `$302B-$302E == 0` in **every** frame of all 11 goldens
(108 frames carry the condition, 0 violations) [V-live].

`$11BE`: when `$14 & $FF == 0`, `$303B/$303C` increment and
`$303D/$303E` decrement — once per 256 frames [V-live: the drift frames are
exactly 256 apart in every scenario that runs long enough].

## 8. INIT [V-stat]

`$0628` clears `$3000-$30FF` and `$0580-$05FF`, loads `$303B-$303E` from
`$0941-$0944`, `$308D := $60`, `$308E := $A0`, `$307B := $9F`, and copies 80
bytes from `$2512` to the DL (`$0707`). The trace samples it across two frames:
the first shows the cleared block with `$307B = $9F` but the *old* DL, the
second the re-copied DL. The validator detects the second as the re-sync point
and excludes the first [V-live].

## 9. Validation

`tools/movement_validate.py` reconstructs the trace regions, seeds the model
from frame 0, derives the externally-decided events (spawn/hit/despawn/fire/
expire) and the `$14` anchor, then compares seven windows per frame:

| win | bytes | content |
|---|---|---|
| A | `$051F-$0562` | display-list copy window (68 B) |
| B | `$3008-$3010` | the nine HSCROL counters |
| C | `$302B-$3032` | shot X = PMG position sources |
| D | `$303B-$303E` | boat drift |
| E | `$308D-$308E` | player X |
| F | `$307A`/`$307B` | presentation flags |
| G | `$00CA-$00CD` | title/bonus message pointers |

Actual output (2026-12-16, `python tools/movement_validate.py`, exit 0; two
consecutive runs byte-identical):

```text
scenario                   frames    cmp A:$051F-$0562 B:$3008-$3010 C:$302B-$3032 D:$303B-$303E E:$308D-$308E F:$307A/$307B G:$00CA-$00CD resync  excl stall   3013lag
title_attract                 400    399           0           0           0           0           0           0           0      0     0     0   399/399
title_option                  400    377           0           0           0           0           0           0           0      0     0    22   377/377
title_select                  400    377           0           0           0           0           0           0           0      0     0    22   377/377
play_idle                     413    411           0           0           0           0           0           0           0      1     1     0   411/411
play_fire                     713    711           0           0           0           0           0           0           0      1     1     0   711/711
play_move                     613    611           0           0           0           0           0           0           0      1     1     0   611/611
p2_fire                       641    616           0           0           0           0           0           0           0      1     1    22   616/616
attract_timeout              4400   4335           0           0           0           0           0           0           0      1     0    62 4335/4335
round_idle_expiry            6004   6002           0           0           0           0           0           0           0      1     1     0 6002/6002
bonus_two_player_highscore   7855   7828           0           0           0           0           0           0           0      2     2    22 7827/7828
start_during_play             232    227           0           0           0           0           0           0           0      2     1     0   227/227
----------------------------------------------------------------------------------------------------------------------
frames compared: 21894 x 97 window bytes = 2123718 bytes
total byte mismatches: 0
RESULT: PASS
```

Cross-checks reported per scenario: the `$14` anchor (the first frame whose boat
bytes match the drift pattern) and the 256-frame spacing of the drift frames —
ok in all 11; the static tables `$15AC-$15B7` and `$1F6A-$1F75` are byte-identical
to the extracted image and constant on every one of the 21,910 frames (the
palette/CHBASE tables do not change within these runs); `$3013+s` equals the
*previous* frame's `$3023+s` on
21,893/21,894 compared frames — the single exception is `bonus` f7817, the
round-end frame immediately before the INIT re-sync at f7819 — which confirms
§11's exclusion of `$3011-$3015`.

Inputs the traces do not capture, and how the validator supplies them: the
joystick direction (`meta.input_timeline`; the label→bit mapping is
`centre = $0C`, `left = $08`, `right = $04`, so a held direction clears its bit
[V-live: 1 px/frame while held, and the clamp values 55/200 match §7]); the OS
frame counter `$14` (anchored on the first drift frame, phase-verified against
the observed `$307A` toggle); the target slot events (diffed between consecutive
frames); the INIT re-initialisations (signature-detected).

## 10. Per-frame DISPLAY MODEL STATE (Stage 3 input)

`python tools/movement_validate.py --dump-all --out docs/display_model_state.json`
writes the derived display state for **every frame of all 11 goldens**
(21,910 frames, 3.7 MB):

* `row_table` — 27 entries: screen row, DL address, mode kind (`blank`/`mode4`/
  `mode2`), CHBASE (`$38`/`$20`) and `hscrol_idx` (the `$3008+n` counter the row
  displays, `null` when the row has none).
* `frames[]` — per frame: `f` (trace frame), `m` (`$04C6`), `l` (`$04CE`),
  `p` (`$04C7`), and for each of the 16 HSCROL rows its 16-bit LMS pointer `x`
  and fine counter `c`, in `row_table` order.

`--dump-display NAME [--frames N]` does the same for one scenario. The LMS
pointers come from the same DL bytes that window A validates byte-for-byte, and
the counters from window B, so the dump needs no separate verification.

## 11. Scope exclusions (stated, not hidden)

* **`$30B0`/`$30B1`** are set by the presentation block but consumed by the
  foreground in the same frame, so every post-VBI sample reads 0; only
  `$307A`/`$307B` are compared (window F). [V-live]
* **`$3011-$3015`**, the tail of the task's `$3008-$3015` window, are written by
  the ship-graphics block `$0A8C-$0AD5` as a one-frame-delayed copy of
  `$3023-$3027`; not movement state, and already modelled by
  `tools/collision_model.py`. [V-stat + V-live: exact one-frame lag in 9/11
  goldens, 4 violating bytes on INIT frames]
* **The first cadence beat of each play epoch** is not executed by the game: the
  presentation block does not run on the first beat after a mode change.
  Excluded and listed per scenario (`play_*` f2, `p2_fire` f30, `bonus` f30 +
  f7818, `start_during_play` f1). [V-live]
* **Stalled frames** — the recorded block is byte-identical to the previous one,
  so the deferred VBI produced no state change (the OPTION/SELECT menu pause in
  `title_option`/`title_select` f63-84, the `attract_timeout` countdown,
  `p2_fire`/`bonus` f3-24). The model is not advanced and the frame is not
  compared. [V-live]
* **INIT boundary frames** (`play_*` f0, `p2_fire` f28, `attract_timeout` f3554,
  `bonus` f28 + f7818, `start_during_play` f1 + f188) are stepped but not
  compared; the frame *after* each is the re-sync point. [V-live]
* Round/mode management, the `$1056-$1173` round-end evaluation and the
  `$04C6` transitions are detected and re-synchronised, not modelled (4d), as in
  4a/4b.
* Boot-time state before frame 0 (the model initialises from the trace's frame-0
  image), as in 4a/4b.
* The palette masks `$4E`/`$4F` are not captured by the traces; the observed
  `$15B2-$15B7 == $15AC-$15B1` is an identity, so the masks stay unidentified
  (open item, carried over from 4a).
* `$15D4[6] == $15D4[7] == $32` (a duplicate) and the unreferenced `$14C9` are
  noted oddities of the row-offset table, not modelled behaviour.

Open items for the lead: (1) whether the `$D01F` bit-0 test at `$09D6` deserves
its own note in `docs/atari_symbols.md`; (2) the `$30A6`/`$30A8` round-phase
flags are used here only as an input to the shot-X clear — their full semantics
belong to 4d.

---

Lead verification (2026-12-15, step 4c): the validator was re-run by the lead twice on the
host - exit 0, byte-identical output, 0 mismatches over 2,123,718 compared bytes (21,894
frames x 97 window bytes: DL $051F-$0562, $3008-$3010, $302B-$3032, $303B-$303E,
$308D-$308E, $307A/$307B, $00CA-$00CD), `RESULT: PASS`. `docs/display_model_state.json`
(per-frame display model state, 11 scenarios) parses. Accepted. The subagent's corrections
(attract page-flip lags one frame; $D01F bit-0 clear truncates the VBI; $304E+s reloaded per
spawn; round-over phase clears $302B-$302E; $3013 is a one-frame-delayed mirror) are
recorded above with their evidence.

---

# Round, mode and timer flow (Stage 1 step 4, sub-task d)

Scope: the per-frame game/round state machine the other three models treat as
external — the mode flag `$04C6` and every write site, the INIT chain
(INIT_ATTRACT `$0600` / INIT_GAME `$0612` / INIT_SHARED `$0628`), the timer
block (`$1022-$1041`), the round-end evaluation at expiry (`$1044-$112B`)
and the results block (`$112C-$1180`), the foreground console/timeout loop
(`$0788-$0869`), the title-page state (rank row `$2EB8-$2EBF`, HIGH SCORE
row `$2ED6-$2EDD`, message row `$26C6-$26DF`, `$CA-$CD` pointers), and the
attract timeout `$04CC/$04CD`. Model `tools/flow_model.py`, validator
`tools/flow_validate.py` (host-only, no emulator). It reuses nothing from
4a-4c at run time except their conventions (frame-0 seeding, event
injection, INIT re-sync); the 4c `display_model_state.json` is untouched.

## 1. Byte map [V-stat]

| Bytes | Meaning | Written / read by |
|---|---|---|
| `$04C0-$04C5` | scores, BCD, interleaved P0/P1 (hi/mid/lo: `$04C0/$04C2/$04C4` = P0, `$04C1/$04C3/$04C5` = P1) | hit add `$0D54/$0D5C` (4b); INIT_GAME clear `$061C-$0620` |
| `$04C6` | mode: 1 = attract/title, 0 = play | `$0602` (INIT_ATTRACT), `$0619` (INIT_GAME), `$0864` (foreground START), `$09E2` (VBI START press), `$1121` (bonus continuation, writes 0), `$1128` (return, writes 1) |
| `$04C7` | last-player index (SELECT toggle) | `$0821`; selects the live player for fire (4b), movement (4c) and the HUD score rows; read `$079`-territory paths (`$0E40+`, `$0DFD+`, `$0FA6+`) |
| `$04C8-$04CA` | best score (BCD pair bytes, lo/mid/hi order `$04C8`/`$04C9`/`$04CA`) | round-end copy `$1074-$1083`; title row reads them `$0FF5-$1006` |
| `$04CB` | constant `$0F` after any INIT | `$0667`; never written elsewhere |
| `$04CC/$04CD` | 16-bit attract timeout, init `$8F00` | `$0607-$060C`, round-end re-arm `$10CF-$10D6`, bonus-branch zero `$10E1-$10E3`, INIT_GAME zero `$0622-$0625`; VBI decrement `$099D-$09AD`; foreground window check `$07A8-$07B7` |
| `$04CE` | level: 0 = ADMIRAL, 1 = ENSIGN (OPTION toggle) | `$0842`; selects the rank-row table half (`$1009`), the title-buffer variant at INIT (`$070B/$0724`), the spawn cadence (4a) and the `$CA-$CD` values (`$0B62-$0B88`) |
| `$04CF` | never written in the goldens (constant `$00`) | — |
| `$3087` | round timer, BCD, init `$99` (displayed at `$05BC` via `$0FE5`) | INIT `$076A`; timer block `$1031-$103D`; bonus re-arm `$30` `$111C` |
| `$3088` | 0-59 frame divider of the timer | timer block `$1027-$1033` (sole writer) |
| `$3089` | elapsed-seconds counter, +1 per `$3088` wrap | timer block `$1041` (sole INC site — the static-scan caveat in HANDOFF is confirmed live here: 22k frames, no other writer needed) |
| `$30A6` | rounds-expired counter / results-phase flag | round-end `$1089`; block clear |
| `$30A8/$30A9` | per-player "qualified" flags (P0/P1) | INIT `$066C-$066F` (=1); round-end `$10B2-$10CC`; read by the fire path (4b) and the results block (`$1135/$115D`) |
| `$30AE/$30AF` | bonus threshold, BCD (`$30AE` = low pair, `$30AF` = high pair) | re-arm `$1092-$10AA` = BCD(5 + 45×`$30A6`); bonus branch +`$45` `$10F4-$1103`; block clear |
| `$308D/$308E` | player X (fire source) | INIT `$06BC/$06C3` (`$60`/`$A0`); stick motion is 4c's |
| `$26BE-$26E5` | message rows (window `$26C6-$26DF` compared) | INIT clear `$0672-$067A`; bonus write `$10E8-$1117` + `$1260` |
| `$2EB8-$2EBF` | rank row, screen codes | rank render `$1009-$1021` every full VBI |
| `$2ED6-$2EDD` | title HIGH SCORE row (6 digits + 2 residual) | `$0FF5-$1006` + `$1358` every full VBI |
| `$00CA-$00CD` | message/bonus pointers | presentation block `$0B62-$0B88` (cadence 4c); INIT does not clear them |

## 2. Mode flag and the two VBI exit paths [V-stat + V-live]

`$04C6` write sites: `$0602` (INIT_ATTRACT → 1), `$0619` (INIT_GAME → 0),
`$0864` (foreground START consumption → 0), `$09E2` (VBI START press → 0),
`$1121` (bonus branch → 0, no-op value-wise), `$1128` (expiry return → 1).
The VBI carries two early exits that matter to the flow:

* **START press** — `$09D6-$09E5`: `$D01F` bit 0 clear → `INC $3001`,
  `$04C6 := 0`, `JMP $E462` (XITVBV). The frame's VBI ends there: no
  spawns, no timer, no HUD. The foreground then consumes `$3001` at
  `$0854` → `$085C` → `$0612` (INIT_GAME) — visible in the NEXT frame's
  sample (start_during_play f0: `$04C6=0` in-sample, the INIT clears not).
* **Console hold** — `$09E8-$0A02`: while `$02FC == $0A` (the SELECT/
  OPTION release-wait loop `$0824-$082E` / `$0845-$084F` parks the key
  state there) the VBI mutes POKEY, zeroes `$3012` and exits. Everything
  after `$0A03` — spawn, timer, round-end, HUD, rank row — is skipped.
  The timeout countdown at `$099D` runs BEFORE both exits and therefore
  on every frame (verified: title_option decrements `$04CC/$04CD` through
  the whole hold).

This is the mechanism behind the "stalled" frames 4c reported (title_
option/select f63-84): during a hold the VBI state simply does not advance.

## 3. INIT chain [V-stat]

* **INIT_ATTRACT `$0600`**: `$04C6=1`; `$04CC=0`, `$04CD=$8F`; then
  INIT_SHARED. (Boot and attract-timeout re-init path, via `JMP ($000A)`.)
* **INIT_GAME `$0612`**: `$3000=0`; `$04C6=0`; `$04C0-$04C5 = 0` (six
  stores, X=5..0); `$04CC=0`, `$04CD=0`; falls into INIT_SHARED. THE BEST
  SCORE `$04C8-$04CA`, `$04C7` and `$04CE` SURVIVE a restart (verified:
  bonus f7818+ keeps best `00/81/00`, player 1).
* **INIT_SHARED `$0628`** (what it clears, in program order): POKEY mute;
  `$3000-$30FF` block clear (`$063D-$0650` — includes `$3087-$3089`,
  `$30A6`, `$30A8/$30A9`, `$30AE/$30AF`, `$308D/$308E`, `$30B0-$30B2`,
  and the 4b gun bytes `$303F-$3044`/`$3023-$3032`); `$0580-$05FF` clear;
  `$02C0-$02C8` preset; `$04CB := $0F`; `$30A8 := $01`, `$30A9 := $01`;
  `$26BE-$26E5` clear (40 bytes — the message rows); player glyphs and
  `$303B-$303E` boat X; shot X/life clears; `$307B := $9F`;
  `$308D := $60`, `$308E := $A0`; PMG/boat presets; `$022F/$0230/$0231/
  $D01D/$D20F/$026F` presets; **`$3087 := $99`** (`$076A`); VVBLKD install;
  `INC $3000`; `$3001 := 0`; `$4D := 0`; `$02FC := $FF`. It does NOT touch
  `$04C7`, `$04CE`, `$04C8-$04CA` or the message pointers `$CA-$CD`.
* **Held START re-init**: while START stays down, every VBI re-runs the
  `$09D6` path, so the foreground re-runs INIT_GAME every frame; samples
  land mid-INIT (`$3000`/`$3087` read `$00` between the block clear and
  the `$076A` re-arm). The goldens show 2-4 churn frames per press
  (start_during_play f0-f4, bonus f7817-f7821); the validator excludes
  exactly those frames and re-syncs at the first clean counting frame —
  the same "detect and re-synchronise" convention 4b/4c used.

## 4. Timer block `$1022-$1041` [V-stat + V-live]

Only in mode 0: `INC $3088` every full play VBI; when the result is `$3C`
(60): `$3088 := 0`, `$3087 := $3087 - 1` (BCD, `$1036-$103D`),
`INC $3089`. Evidence: `$3088` walks `$01..$3B` then wraps with the
decrement and the `$3089` increment in the SAME frame (round_idle_expiry:
99 wraps → `$3089 = $63` at the decision frame f5943; bonus: `$3089 = $63`
at f5971 and `$81` = 129 at f7771). The ABSOLUTE first-increment frame is
boot-phase dependent (measured: f4 in the play_idle/play_fire/play_move/
round_idle recipes, f32 in p2_fire/bonus after their START at f28, f5 in
start_during_play — the ±1 first-boot jitter class of
docs/atari_traces.md §6/§8.1); the validator pins it per episode from the
golden (`timer_first_inc`) and validates the 60-frame period, the wrap
semantics and the decision alignment, not the phase itself. Note the
earlier trace note "wraps at 64+60k" is recipe-specific; the invariant is
"first increment frame + 60k".

## 5. Round end at expiry `$1044-$112B` [V-stat + V-live]

Entry: mode 0 AND `$3087 == 0` (the frame the BCD decrement lands on `$00`
— decision and expiry are the same VBI, measured). In code order:

1. **Best-score copy** (`$1056-$1086`), X = 1 then X = 0: whole-triple
   lexicographic compare of (`$04C0+X`, `$04C2+X`, `$04C4+X`) against
   (`$04CA`, `$04C9`, `$04C8`); copy when strictly greater at any pair
   (the equal-at-all-pairs case also "copies" — a no-op). Both players are
   scanned regardless of `$04C7` (verified: `$04C7=1` scenarios still copy
   the P0 triple). Bonus f5971: P1(00,42,00) then P0(00,63,00) → best
   `00/63/00`; f7771: P0(00,81,00) → `00/81/00`.
2. **`INC $30A6`** (`$1089`).
3. **Threshold re-arm** (`$1092-$10AE`): `$30AE := $05`, `$30AF := $00`,
   then BCD-add `$45`, `$30A6` times (SED/CLD around the loop) → the ladder
   is BCD(5 + 45×`$30A6`): level 1 → `$50` (verified round_idle f5943),
   level 2 → `$95` (verified bonus f7771; note NOT `+45` again — the
   re-arm replaces, the bonus branch adds).
4. **Qualification flags** (`$10B0-$10CC`), X = 1 then X = 0: clear
   `flag[X]`; set it when `score[$04C0+X] > $30AF`, or equal and
   `score[$04C2+X] >= $30AE`. Verified: f5971 P0 63 ≥ 50 → `$30A8=1`,
   P1 42 < 50 → `$30A9=0`; f7771 both < 95 → both 0.
5. **Timeout re-arm `$8F00`** (`$10CF-$10D6`) happens BEFORE the branch.
6. **Branch** on `$30A8 | $30A9`:
   * **bonus** (`$10E1-$1124`): `$04CD := 0` (timeout disabled for the
     continuation round); threshold += BCD `$45`; message row `$26C6` :=
     "NEXT BONUS TIME AT " (19 chars, `$11F1`, screen-code via `$10E8-$10F2`)
     + the new threshold digits via `$1260` (high pair `$30AF` at `$26D9`,
     low pair `$30AE` at `$26DB`, `$00` at `$26DD`) — verified byte-exact
     `NEXT BONUS TIME AT 009500`; `$3087 := $30`; `$04C6 := 0` (play
     continues).
   * **no bonus** (`$1126-$1128`): `$04C6 := 1` (attract); the timeout
     stays `$8F00` and counts down again.
7. The **results block** (`$112C-$1180`) runs on the same and every later
   VBI: with `$30A6 != 0` it clears the shot-X bytes per qualification
   flag (`$302B-$302E`/`$D004-$D007` for `$30A8==0`, `$302F-$3032`/
   `$D000-$D003` for `$30A9==0`) and calls `$1244` (message → `$0580+`
   buffer); with both flags clear it also reaches the RELOAD/ammo label
   loop (`$1181-$11BC` → `$05B2+`). None of these bytes is in the compared
   windows (4b/4c own `$302B-$3032`; `$0580`/`$05B2` are display-side).

## 6. Foreground loop `$0788-$0869` [V-stat + V-live]

Per foreground iteration: wait for `$14` (`$0788-$078C`); `$02FC` latch
check (`$078E-$0795` → `$0854` when latched); mode test (`$0798`): in
attract clear `$3084/$3085` and run the title-music player `$086A` — which
waits for `$14` to advance by 2 (`$086E-$0870`), i.e. an attract iteration
takes ~3 frame ticks (measured: `$30B2` steps ~once per 3 frames; 134
distinct values in 400 frames); then the timeout window check (`$07A8`:
`$04CD != 0` and not negative → zero both and `JMP ($000A)` = re-init);
then the `$30B0/$30B1` presentation-buffer consumes (`$07BA-$0810`); then
SELECT (`$0812-$0830`) and OPTION (`$0833-$0851`) toggles with their
release-wait loops; then `$3001` check (`$0854`) → START consumption
(`$085C-$0867`: `$022F/$D40F` clear, `$04C6 := 0`, `JMP $0612`).

Measured toggle latency: the key is seen by the foreground at press+1 and
the toggle lands in that frame's sample at **press+2** (four episodes:
title_option/title_select f60→f62, p2_fire/bonus f0→f2); the hold-exit
window is [press+2 .. release-frame] inclusive (the release frame's VBI
still runs before the foreground restores `$02FC`; the first full VBI after
a hold is release+1 — title_option rank row rewrites at f85, release f84).

**Attract re-init cadence**: in attract the check runs once per ~3-frame
iteration. The single window entry in the whole golden set (attract_timeout)
reproduces only with the check phase ≡ 2 (mod 3): the value first enters
the window `$01-$7F` (high byte) at f3552 (`$7FFF`), the check frames fall
on f3551/3554 (phase 2 misses 3552/3553), so the re-init fires at f3554
(mid-INIT sample: timeout `$8F00`, `$3087`/`$3000` still `$00`), the state
is clean at f3555 with one countdown applied (`$8EFF`). Phases 0/1 fire at
f3552/f3553 and are rejected by the validator. The ±1 first-boot jitter
class (docs/atari_traces.md §6) means this phase is calibrated, not derived;
one event constrains it.

## 7. Title-page state [V-stat + V-live]

* **Rank row `$2EB8-$2EBF`** — writer `$1009-$1021`: every FULL VBI,
  X = `$04CE`·8+7 down to `$04CE`·8, `LDA $1204,X / SBC #$20 / STA $2EB8,Y`
  (table `$1204` = "ADMIRAL ENSIGN  !!!!"; rendered rows `21 24 2D 29 32
  21 2C 00` / `25 2E 33 29 27 2E 00 00`, byte-verified). **This closes the
  open "rank re-point" item** (docs/atari_states.md §11 Q2,
  docs/atari_symbols.md §13 Q2, Step-3 finding "title rank re-point at
  recorded frame 85"): there is no delayed re-point writer. In title_option
  `$04CE` toggles at f62, the rank row stays ADMIRAL until **f85** because
  f62-f84 are console-hold VBI exits (§2) — f85 is the first full VBI after
  the f84 release. title_select (same hold, `$04CE` untouched) rewrites the
  same row invisibly; the play scenarios never change it. The 4c "stall"
  window is the same phenomenon.
* **HIGH SCORE row `$2ED6-$2EDD`** — `$0FF5-$1006`: `LDY #0`, then
  `$04CA`/`$04C9`/`$04C8` through `$1358` (BCD nibble → `| $10` screen
  codes), every full VBI. Because the HUD block runs BEFORE the round-end
  block, the row lags a best-score change by one frame (bonus: best changes
  f5971, row follows f5972 `006300`, then `008100` from f7772). Bytes
  `$2EDC-$2EDD` are never written by this path (constant `$00` in all
  goldens).
* **Message row `$26C6-$26DF`** — written only by the bonus branch (§5.6)
  and cleared by INIT_SHARED (§3); persists across attract (verified: the
  f5971 message is still on screen at f7771+, gone after the f7818 restart
  INIT).
* **`$CA-$CD` pointers** — set by the presentation block when `$307B`
  reaches `$10` (`$0B5E-$0B88`): ADMIRAL `26 2D 76 2D`, ENSIGN `C6 2D 16
  2E`. The cadence/countdown (`$307A/$307B`, `$0B36-$0BFD`) is 4c's
  (validated there); the flow validator injects the set frames
  (round_idle f1142, bonus f1170 — both level 0, value `26 2D 76 2D`
  verified) and derives the value from `$04CE`. No ENSIGN set event occurs
  in any golden (no in-play OPTION press) — the ENSIGN value stays [V-stat].

## 8. Two-player aspects [V-stat + V-live]

* Scores, thresholds and qualification flags are per player and
  independent of `$04C7`: the round-end evaluates BOTH players (X=1 then
  X=0) whatever the select state; the best-score copy scans both.
* `$04C7` selects the LIVE player for: the fire path's per-player loop
  (4b), the movement loop (4c: `$04C7=1` runs two iterations), the HUD
  score rows (`$0FA6-$0FCB`: X runs `$04C7`..0 — one row for 0, two for 1;
  row bases `$05AB`/`$05C7` via `$11D3`), and the high-score-row source in
  the original HUD design line. In the compared windows `$04C7` appears
  only as the os byte (input-driven toggle, validated in all four episodes).
* Hit → player attribution for the score injection does NOT use `$04C7`:
  the scoring player is the consumed shot's slot (slot >> 2). The validator
  reads the consumed slot off the shot bytes (life `$3023+s` → 0 and X
  `$302B+s` → 0 in the hit frame with X ≠ 0 before — the scan consumes both
  at `$0D6A/$0D6D`, while decay clears life only and firing re-sets X).
  All 48 golden hits have exactly one consumed slot (ambiguity is a hard
  validator error); attribution cross-checks against the 4b-validated score
  windows because the flow model re-applies the BCD adds itself.

## 9. Validation [V-live]

`python tools/flow_validate.py` on the host (no emulator), 2026-12-16,
run twice — identical output, exit 0 both times:

```
scenario                     frames    cmp  excl  mism hits dec leg  verdict
--------------------------------------------------------------------------------------
title_attract                   400    400     0     0    0   0   0  PASS
title_option                    400    400     0     0    0   0   0  PASS
title_select                    400    400     0     0    0   0   0  PASS
play_idle                       413    409     4     0    0   0   0  PASS
    episodes: start f0..f3 (count@f4)
play_fire                       713    709     4     0    1   0   0  PASS
    episodes: start f0..f3 (count@f4)
play_move                       613    609     4     0    0   0   0  PASS
    episodes: start f0..f3 (count@f4)
p2_fire                         641    637     4     0    3   0   0  PASS
    episodes: start f28..f31 (count@f32)
attract_timeout                4400   4399     1     0    0   0   0  PASS
    episodes: attract_reinit f3554..f3554
round_idle_expiry              6004   6000     4     0    0   1   0  PASS
    episodes: start f0..f3 (count@f4)
    $CA-$CD set at: [1142]
    round-end decisions at: [5943]
bonus_two_player_highscore     7855   7846     9     0   44   2   0  PASS
    episodes: start f28..f31 (count@f32); start f7817..f7821 (count@f7822)
    $CA-$CD set at: [1170]
    round-end decisions at: [5971, 7771]
start_during_play               232    223     9     0    0   0   0  PASS
    episodes: start f0..f4 (count@f5); start f188..f191 (count@f192)
--------------------------------------------------------------------------------------
TOTAL: 1542240 hard-window bytes compared, 0 mismatches, 0 violations -> agreement 100.0000%
```

22,071 recorded frames (matches docs/atari_traces.md), 22,032 compared,
39 excluded episode frames; 70 hard bytes/frame:
os `$04C0-$04CF` (16), blk `$3087-$3089/$30A6/$30A8-$30A9/$30AE-$30AF` (8),
message row (26), rank row (8), title row (8), `$CA-$CD` (4).

Cross-checks that came out of the run: 48 hit events total (44 bonus +
3 p2_fire + 1 play_fire) — equal to 4b's independently validated hit
count; 3 round-end decisions (f5943 / f5971 / f7771) at the frames the
trace doc predicted (±1 boot-jitter class); 48-hit score attribution
reproduces every score byte of the 11 goldens; the bonus interval
f5971→f7771 = 1800 frames = exactly 30 × 60 (the `$30` re-arm);
`$3089` reads 99/129 at the two bonus decisions as documented.

Legality checks (independent of the model): hits and row changes only on
full-VBI frames; every `$04CC/$04CD` change is a decrement, an episode
boundary or a round-end; `$30B0/$30B1 == 0`, `$04CF == 0`, `$04CB == $0F`
on every frame; report-only zero ranges (`$308A-$308C`, `$308F-$3092`,
`$309D-$30A4`, `$30A7`) stay zero; `$308D/$308E` are back at `$60/$A0`
after every INIT resync.

## 10. Scope exclusions (stated, not hidden)

* **4b/4c/4e bytes inside the wider `$3084-$30B2` span are report-only**:
  `$3084/$3085` (SFX counters — set by fire/hit, decayed by the sound
  code), `$308D/$308E` beyond their INIT values (stick motion — 4c; only
  the INIT value is checked here), `$3093/$3094` (fire-path scratch),
  `$3095-$309C` (GTIA collision latch — hardware input, 4b), `$30A5`
  (type-7 banner timer — 4a), `$30AA-$30AD` (VBI scratch), `$30B0/$30B1`
  (presentation flags — zero-invariant checked), `$30B2` (music step —
  4e). The zero-invariants and the INIT-value checks above are enforced.
* The results block's own writes (`$302B-$3032`, `$D000-$D007`, the
  `$0580+` message buffer, the `$05B2+` RELOAD/ammo labels) are outside
  the compared windows; the model documents them but does not predict them
  (4b/4c/display cover the equivalents).
* `$303F-$3044` (reload/ammo/cooldown) are cleared by the INIT block
  clear but belong to 4b; not in the windows.
* The INIT-side title double-buffer copy (`$28A6/$29E6/$2B26/...` selected
  by `$04CE` at `$0707-$0730`) is display-side, outside the windows.
* Sub-frame input-application timing: where the runner's manual `apply()`
  episodes differ from segment-driven ones by one frame (bonus second
  START: first clean count at f7822 = press+5 vs the usual press+4), the
  validator anchors the episode end at the golden's first clean counting
  frame and excludes the churn — the same convention 4b/4c used for their
  INIT boundaries. The disassembly cannot distinguish these cases; the
  goldens can.
* The 3-frame attract check cadence phase is calibrated against the single
  observed re-init (phase 2 of {0,1,2}; the other phases fire at f3552/
  f3553 and are rejected). A second window entry would be needed to confirm
  the phase independently.

## 11. Open items after 4d

* None new blocking. The rank re-point question is closed (§7). Carried
  forward from earlier steps and untouched here: the `$30A5` type-7 banner
  cadence never exercised in play (4a), the `$15E4-$1997` data identity,
  and the sound-state model (4e — `$30B2`/POKEY side of this window).
* For the port (Stage 5): the flow model is the reference for the NES
  round/mode machine — mode flag, INIT contents, timer divider, expiry
  decision order (best → counter → threshold → flags → branch), the
  one-frame HUD lag and the console-hold VBI exits all reproduced here are
  behavioural requirements, not Atari artefacts (the `$02FC` latch and the
  music-wait cadence ARE artefacts — on the NES the equivalent is "input
  menu state suppresses simulation frames", already 4c's note).

---

Lead verification (2026-12-15, step 4d): the flow validator was re-run by the lead twice on
the host - exit 0, byte-identical output, 0 mismatches / 0 legality violations over
1,542,240 hard-window bytes (22,032 of 22,071 frames x 70 B), 100.0000% agreement.
Accepted. Closure note: the attract title rank re-point has no delayed writer - the f85
change in `title_option` is the first full VBI after the release-wait VBIs that skip the
rank render ($09E8 path); recorded here and pointed to from `docs/atari_traces.md` and
`docs/atari_symbols.md`.

---

# Sound state (Stage 1 step 4, sub-task e)

Scope: the game's sound STATE as visible from the goldens — the stable RAM copies the
sound code writes — plus the POKEY register-write **schedule** the disassembled code
computes per frame (extracted from the image constants, not captured live). Model
`tools/sound_model.py` (`SoundModel`), validator `tools/sound_validate.py` (host-only,
deterministic, no emulator). Out of scope by design: the live POKEY inventory (step 6),
the audible synthesis, and anything downstream of the sound bytes.

## 1. Byte map — which sound bytes exist [V-stat]

Whole-image scans of the sound code paths (`$086A-$08C0`, `$09E8-$0A02`, `$0EE9-$0F70`,
`$0628-$0639`, `$0760`) find exactly these RAM writes:

| Bytes | Meaning | Written by |
|---|---|---|
| `$3084` | shot-SFX counter | set `$1F` `$0E9B` (fire), attract clear `$079F`, DEC `$0EF4`, INIT block clear |
| `$3085` | explosion-SFX counter | set `$20` `$0D75` (hit/record), attract clear `$07A2`, DEC `$0F09`, INIT block clear |
| `$30B2` | title-music step | INC `$0872` (foreground `$086A` player only), INIT block clear |
| `$3012` | console-hold scratch | written `$09FD` (VBI console-hold exit, value 0); never read |

There is **no `$3086`** (no `STA/LDA $3086` anywhere in the image) and no other sound-
associated byte in the `blk` (`$3000-$30B2`) or `disp` (`$0500-$05FF`) windows — the
`disp` writes near the HUD (`$05B4+`) are the RELOAD/ammo labels (4d), not sound. The
only other POKEY write site in the image is the unreachable legacy blob at `$19E5`
(`STA $D200,Y`, zeroes `$D200-$D207`) in the no-callers `$19xx` region the RNG/spawn
§3 already marks dead (the `$19ED STA $14` site). POKEY registers themselves are **not** captured per frame in the
goldens (only boundary `hw_samples`) — that is the step-6 item.

## 2. Register map and AUDC layout [V-stat + Mapping the Atari]

Even/odd split confirmed both by the disassembly's own usage (pitch tables go to `$D200/
$D202/$D204/$D206`, control bytes to `$D201/$D203/$D205/$D207`) and by the init mute
(writing 0 to the four odd addresses = volume 0): `$D200 AUDF1, $D201 AUDC1, $D202
AUDF2, $D203 AUDC2, $D204 AUDF3, $D205 AUDC3, $D206 AUDF4, $D207 AUDC4, $D208 AUDCTL`
(plus `$D20F` status written `$03` at `$0760`). AUDC bit layout per *Mapping the Atari*
/ Altirra HW ref (**corrected 2026-12-16**): bits 7-5 = distortion/poly selector,
bit 4 = volume-only (never written by the game), bits 3-0 = volume. `$A0|vol`
(distortion `101`) = **no poly = pure tone**: title voices 1-4
(`$A6/$A4/$A4/$A0|vol`) and the ch4 special; `$22..$25` (`001`) = 5-bit-poly buzz
(ch3, noise clock `63920/($2C+1)` = 1420 Hz); `$00..$0F` (`000`) = **5-bit + 17-bit
poly = noise** — the shot (ch1) and explosion (ch2) envelopes' low nibble is the
volume, but the waveform is noise, not a square wave. The title voice 4 (`$D206`
AUDF `$0921` = `$90..$FF`, AUDC4 `$A7..$A0`) is the **bass** (125-220 Hz), not a
high line. The captures pin the ch3/ch4 `$14`-indexed patterns at
`$14 = frame + 58 (mod 64)`; the SFX envelopes index the **pre-decrement** counter
(§3). AUDCTL is zeroed once at init (`$062D`) and never written again — the
17-bit-poly bit stays 0 all session, as 4a §7 already recorded for `$D20A` [V-stat].
Live verification, the 2A03 rewrite and its residuals: **docs/STAGE6_SOUND.md**.

## 3. In-play SFX counters `$3084`/`$3085` [V-stat + V-live]

* **Sets.** Fire path `$0E40` (`$3084 := $1F`, `$0E9B`) — play mode only (`$04C6 == 0`
  gate); scan hit/record `$0D75` (`$3085 := $20`). Both counters set *before* the
  `$0EE9` block in the same VBI, so a fire frame that is also an odd-`$14` frame shows
  the post-decrement value (golden: play_fire f13 = `$1E` [V-live]).
* **Decrement block `$0EE9-$0F18`.** Runs on odd-`$14` frames only (`$0EEB AND #$01`):
  `if $3084: A ← $3084; DEC $3084; X ← A; $D201 ← $1EC2[X]; $D200 ← $1EA2[X]` then the
  same for `$3085` (`A ← $3085; DEC; $D203 ← $1EE2[X]; $D202 ← $1F02[X]`, code order
  FREQ-then-CTRL). **X is the PRE-decrement counter** (live captures: 1710/1710 SFX
  writes match pre-dec; the old post-dec rule matches only 628/1710). The first boom
  write uses X = `$20`, one past the tables — the contiguous-table edge (AUDF2
  `$1F02[32]`=`$1F22[0]`=`$22`, AUDC2 `$1EE2[32]`=`$1F02[0]`=`$40` = vol 0). The
  counter reaching 0 leaves the register at its last written value (volume 0) — the
  block writes nothing more while the counter is 0.
* **Envelopes (extracted from the image)** — indexed by the *PRE-decrement* counter
  (capture-verified 2026-12-16):
  - shot ch1: CTRL `$1EC2` = `08×9, 07×3, 06×3, 05×3, 04×3, 03×3, 02×3, 01×2, 00×2`
    in the write order (X = `$3084` before DEC, `$1F`→`$01`) → "volume 8 → 0";
    FREQ `$1EA2` = `06×8, 05×8, 04×8, 03,03, 02,02, 01,01, 00,00` (rising divider).
  - explosion ch2: CTRL `$1EE2` = `00,00,01,01,01,01,01,02,02,02,02,03,04,05,06,07,
    08,09,0A,0B,0C,0C,0C,0D,0D,0D,0E,0E,0E,0F,0F,0F` → "volume 15 → 0"; FREQ `$1F02`
    = `40,41,…,5E,5F` (rising divider); X = `$3085` before DEC, `$20`→`$01` (X=`$20`
    = the index-32 edge above).
  `$3084` counts down `$1F→$00` (31 writes), `$3085` `$20→$00` (32 writes) — tables
  indexed `$1F→$01` / `$20→$01` — both reproduced byte-exactly in the fire scenarios
  [V-live: 304 + 262 + 4,174 + 97 observed decrements, all consistent with one parity
  phase per scenario].
* **Parity phase is per-scenario** (external writer, 4a §3): `play_fire`/`p2_fire`/
  `bonus`/`start_during_play` all decrement on odd *trace frames* in their own phase
  (`start_during_play` phase 0 vs the others' 1); the validator derives the phase from
  the observed decrements and checks every observation (4b §8 convention) [V-live].
  The live sound captures pin the absolute phase: **`$14 = frame + 58 (mod 64)`** in
  every play scenario (ch3 candidates `[2,10]`, ch4 `[58]`) — the same rule read
  without the absolute phase.
* **Attract clear.** The foreground clears both counters every iteration in attract
  (`$079F`/`$07A2`, `$04C6 == 1` branch `$0798`) — all three title scenarios and
  `attract_timeout` hold 0 throughout [V-live]. The clear lands in the capture of the
  mode-transition frame itself: bonus `$3084/85` were non-zero at f7770 (`$11/$13`),
  the capture at f7771 (mode 0→1) reads 0 [V-live].

## 4. Type-5/6 periodic noise (ch3) and type-7 tone (ch4), `$0F19-$0F6D` [V-stat]

Play mode only (`$04C6 == 0` gate at `$0F1C`/`$0F4D`; both blocks run in the same VBI,
ch3 first):

* **ch3:** scan `$304A, $3049, $3048` (slot order 2→0) for type 5 or 6 — any hit
  writes `$D204 ← $2C` (fixed divider) and `$D205 ← $1F22[$14 & $0F]`
  (`22 22 23 24 25 24 23 22 | 22 22 23 24 25 24 23 22`, a 16-entry periodicity
  pattern); no type-5/6 target writes `$D205 ← 0` (mute; `$D204` keeps `$2C`).
* **ch4:** `$3049` (slot 1) `== 7` → `$D206 ← $60` and
  `$D207 ← $1F32[($14 >> 2) & $0F]` (`A6 A6 A5 A5 A4 A4 A3 A3 A2 A2 A2 A2 A1 A1 A1
  A1`); otherwise `$D207 ← 0` (mute). The type-7 target is the special slot-1 banner
  target of 4a §5; its life spans frames make the ch4 tone a per-frame presence, not
  an event [V-stat].
* Both blocks are *state* tests, not edges: the registers are re-written every play
  VBI. The golden frames confirm both branches fire in real play (type-5/6 live on
  2,496-3,993 slot-frames in the long scenarios; type-7 on 352-1,149 [V-live]).

## 5. Title-music player `$086A` [V-stat + V-live]

* **Call site:** the foreground attract branch only (`$0798` mode test; play never
  calls it) — in play `$30B2` stays 0 (its last value is the INIT clear) [V-live: all
  play-mode frames].
* **Cadence:** `LDY $14 / INY×2 / CPY $14 / BNE` — waits for `$14` to advance by 2 —
  then `INC $30B2`. With the foreground's own one-frame `$14` wait this is one step
  per 3 displayed frames [V-live: `title_attract` 133 steps / 400 frames, every gap
  exactly 3; seed phase is boot-dependent and scenario-specific (observed: `≡1` in
  `title_attract`, `≡2` in `title_option`/`title_select`/`p2_fire`/`bonus`)].
* **128-active/128-silent blocks:** `INC $30B2 / BPL` — steps `$00-$7F` play, `$80-
  $FF` mute. `title_attract` runs `$60→$E5` inside the recorded window, i.e. it
  crosses `$80` mid-run (values 96..229) and spends the tail of the window in the
  silent block [V-live & V-stat].
* **Per step (active):** `X ← $30B2 >> 2` (0..31 in that half); four pitch writes
  `$D200 ← $08C1[X]`, `$D202 ← $08E1[X]`, `$D204 ← $0901[X]`, `$D206 ← $0921[X]`
  (the 32-entry tables below), then `$D201 ← $A6`, `$D203 ← $A4`, `$D205 ← $A4`, and
  the ch4 volume cycle `$D207 ← ($30B2 & 7) EOR $A7` → `$A7,$A6,…,$A0` (volume 7→0,
  one step per music step). All four voices are pure tones (`AUDC $A6/$A4/$A4/$A0|vol`);
  voice 4 is the **bass** at `$D206` AUDF `$90..$FF` (125-220 Hz), not a high line.
  Silent half: `$D201/$D203/$D205/$D207 ← 0` every step
  (frequency registers keep their last value — the mute is volume-0 on all 4 ch).

Music tables (extracted from the image, `tables_from_image()` re-checks them every
validator run) [V-stat]:

| table | addr | bytes |
|---|---|---|
| P1 → ch1 freq | `$08C1` | `6C 6C 6C 6C 55 55 48 48 40 40 40 55 40 40 40 40 35 35 35 35 2F 2F 48 48 35 35 35 35 35 35 35 35` |
| P2 → ch2 freq | `$08E1` | `90 90 90 90 6C 6C 55 55 55 55 55 6C 55 55 55 55 48 48 48 48 39 39 51 51 48 48 48 48 48 48 48 48` |
| P3 → ch3 freq | `$0901` | `AD AD AD AD 90 90 6C 6C 6C 6C 6C 80 6C 6C 6C 6C 55 55 55 55 48 48 72 72 55 55 55 55 55 55 55 55` |
| P4 → ch4 freq | `$0921` | `D9 D9 90 90 D9 D9 90 90 FF FF AD AD FF FF AD AD D9 D9 AD AD C1 C1 90 90 D9 D9 90 90 D9 D9 D9 D9` |

## 6. POKEY write schedule per frame (computed from the disassembly)

This is the per-frame write list the model reproduces — the contract step 6's live
capture must confirm. `[V-stat]` = address taken from the disassembly; values = the
image constants.

| Register | Ch | Source | Value(s) | When |
|---|---|---|---|---|
| `$D200` AUDF1 | 1 | `$1EA2[$3084−1]` (`$0EFE`) | shot freq envelope `06→00` | odd-`$14` frames while `$3084≠0` |
| `$D201` AUDC1 | 1 | `$1EC2[$3084−1]` (`$0EF8`) | shot volume `8→0` | same; title player writes `$A6`; hold/INIT write `0` |
| `$D202` AUDF2 | 2 | `$1F02[$3085−1]` (`$0F0D`) | explosion freq `40→5F` | odd-`$14` frames while `$3085≠0` |
| `$D203` AUDC2 | 2 | `$1EE2[$3085−1]` (`$0F13`) | explosion volume `15→0` | same; title `$A4`; hold/INIT `0` |
| `$D204` AUDF3 | 3 | `#$2C` (`$0F32/$0F34`) | `2C` fixed | every play VBI while a type-5/6 target is live |
| `$D205` AUDC3 | 3 | `$1F22[$14&$0F]` (`$0F37-$0F3F`) | `22..25` pattern | same; else `0` (`$0F47`) |
| `$D206` AUDF4 | 4 | `#$60` (`$0F56/$0F58`) | `60` fixed | every play VBI while `$3049 == 7` |
| `$D207` AUDC4 | 4 | `$1F32[($14>>2)&$0F]` (`$0F5B-$0F65`) | `A6..A1` pattern | same; else `0` (`$0F6D`); title: `($30B2&7)^$A7` |
| `$D208` AUDCTL | — | `#$00` (`$062D`) | `0` | INIT only |
| `$D20F` | — | `#$03` (`$0760`) | `3` | INIT only (POKEY IRQ status write) |

Plus the non-VBI paths: INIT (`$062A-$0639`: `$D208/$D201/$D203/$D205/$D207 ← 0`, in
that order) and the console-hold VBI exit (`$09EF-$09FA`: `$D201/$D203/$D205/$D207 ←
0`, then `$3012 ← 0` at `$09FD`). The `$09D6` START-press exit and the `$09B5`
"$3000==0" exit write nothing (they jump out before any POKEY code). The
`$14`-indexed bytes (`$D205`/`$D207`) need `$14`, whose absolute phase the goldens do
not pin (only parity, §3) — the validator emits them with a frame-index anchor and
labels the value indicative; step 6 captures the truth.

## 7. Validation

`tools/sound_validate.py` reconstructs `blk`/`os` (same algorithm as `atari_trace.py`),
derives the event inputs from the golden's own bookkeeping and drives `SoundModel` one
frame at a time:

* **events (trace-derived inputs, not re-derived state):** fire frames = shot-life
  0→nonzero transitions (`$3023+s`); `$3085`-set frames = a shot slot fully consumed
  (life and X both nonzero→zero, `$0D68-$0D70`) with a live `$3095-$309C` latch byte
  — the hit/record consumption. Cross-check against 4b (independently validated):
  the derived boom events total **122 = 48 hits + 74 records** (play_fire 1+3,
  p2_fire 3+3, bonus 44+68) — byte-identical event set; the hit/record split comes
  from the target-type flip (4b's hits) [V-live].
* **INIT detection:** window (`$3045-$3062`) nonzero→all-zero while `$3087` reads
  `$00` — finds exactly the six documented INIT frames (start_during_play f1/f188,
  p2_fire f28, bonus f28/f7818, attract_timeout f3554) and nothing else across all
  11 goldens [V-live].
* **`$14` parity:** derived per scenario from the observed `$3084/$3085` decrements;
  every observation must agree with one phase (all do) [V-live].
* **music cadence rules** (§5 + measures): 3-frame step, hold-window freeze with
  re-anchor +3, attract-entry anchor +2, in-play INIT anchor +4 [H, single instance],
  INIT resets `$30B2` to 0, in-play freeze.

Run (2026-12-16, `python tools/sound_validate.py`, exit 0; two consecutive runs
byte-identical):

```text
scenario                   frames    sfx84    sfx85    music    s3012  fire  boom  hit init  par  verdict
---------------------------------------------------------------------------------------------
title_attract                 400    0/400    0/400    0/400    0/400      0     0    0    0   ok  PASS
title_option                  400    0/400    0/400    0/400    0/400      0     0    0    0   ok  PASS
title_select                  400    0/400    0/400    0/400    0/400      0     0    0    0   ok  PASS
play_idle                     413    0/413    0/413    0/413    0/413      0     0    0    0   ok  PASS
play_fire                     713    0/713    0/713    0/713    0/713     12     4    1    0   ok  PASS
play_move                     613    0/613    0/613    0/613    0/613      0     0    0    0   ok  PASS
p2_fire                       641    0/641    0/641    0/641    0/641      9     6    3    1   ok  PASS
attract_timeout              4400    0/4400   0/4400   0/4400   0/4400     0     0    0    1   ok  PASS
round_idle_expiry            6004    0/6004   0/6004   0/6004   0/6004     0     0    0    0   ok  PASS
bonus_two_player_highscore   7855    0/7855   0/7855   0/7855   0/7855   110   112   44    2   ok  PASS
start_during_play             232    0/232    0/232    0/232    0/232      6     0    0    2   ok  PASS
---------------------------------------------------------------------------------------------
TOTAL: 88284 sound-state bytes compared (4 windows x 22071 frames), 0 mismatches
       -> agreement 100.0000%
```

Plus per scenario (validator prints them): the observed `$14`-parity derivation
counts, the boom event breakdown (= 4b's collision events, split hit/record), the
INIT re-sync frames, and — report-only — the computed POKEY write totals per register
across the run (`$D200` 3,554 / `$D201` 4,722 / `$D202` 3,077 / `$D203` 4,245 /
`$D204` 7,156 / `$D205` 18,273 / `$D206` 3,354 / `$D207` 18,273 / `$D208` 6 /
`$D20F` 6; `--pokey NAME:A-B` dumps any frame range). Exit 0 iff 0 mismatches.

## 8. Scope exclusions (stated, not hidden)

* **The POKEY register schedule is not compared against anything** — the goldens do not
  capture POKEY per frame; only the RAM bytes (`$3084/$3085/$30B2/$3012`) are checked.
  The register values are the *contract* for step 6's live inventory. `$D205/$D207`'s
  `$14`-indexed values additionally carry the unknown absolute `$14` phase (labelled
  indicative).
* **Fire/boom events are injected from the golden's own shot bookkeeping** (the same
  convention as 4b's latch feed and 4a's RNG oracle), not re-derived: the validator's
  claim is that the sound state machine reproduces every `$3084/$3085/$30B2` byte
  given those events — the events themselves are 4b-validated.
* **Boot-time state before frame 0** (the models seed from the frame-0 image, as
  4a-4d): the title-scenario `$30B2` seed and the `$14`-phase seed are boot products.
* **The INIT-music re-anchor +4 is [H]** — one observed instance (attract_timeout
  f3554); a second instance would confirm or refute it. The hold re-anchor (+3) and
  attract-entry (+2) rules are each consistent over all their instances (126-133
  steps/scenario).
* **`$3012` is an invariant check, not behaviour**: written only by the console-hold
  path and the INIT clear, always 0 in all 11 goldens — it proves the byte exists and
  is zero; it does not exercise the hold-write path observably.
* **The `$19E5` legacy blob** (writes `$D200-$D207` = 0) is in the no-callers `$19xx`
  region (4a §3) and not modelled.
* **No audible claims**: distortion-mask decode, the volume-0 "silence" behaviour and
  the two-pure-tone claim (`$A6/$A4` = pure per *Mapping the Atari*) are static reads
  (marked [H] where noted); the audio result is step 6's job.

## 9. Open items for step 6 (live POKEY inventory)

1. The actual POKEY register writes per frame during real play (AUDF/AUDC values,
   `AUDCTL`), incl. the volatile `$14`-indexed ch3/ch4 bytes and the true `$14` phase
   (beyond parity).
2. Audible confirmation of: the shot/explosion envelopes (8→0 / 15→0) and their real
   trigger feel; the type-5/6 periodic noise on ch3; the type-7 tone on ch4 (task 4a §5
   "sound channel-4 special-target tone" handoff, now specified as `$D206=$60`,
   `$D207=$1F32[($14>>2)&$0F]`).
3. The title-music phrase: note lengths, the two `$A6/$A4` tone colours, the `$A0-$A7`
   ch4 envelope, and whether the 128/128 active/silent blocks are the intended loop
   (the goldens show one such block ending mid-attract-window).
4. The AUDC distortion-bit semantics (which masks are "pure", per the decode in §2 —
   static reads so far) and the init/boot POKEY state (power-on garbage vs the
   `$062D` mute).
5. The `$19E5` legacy blob's reachability (currently: none).

**Resolved 2026-12-16** by the live sound captures (`tests/data/atari_sound_*.json`)
and the Stage 6 rewrite: item 1 (pre-decrement SFX indexing, `$14 = frame + 58 mod 64`),
item 2 (shot/boom are distortion-000 **noise**, not squares), item 3 (four-voice tune,
voice 4 = bass), item 4 (`$00` = noise, `$A0|vol` = pure tone). See
**docs/STAGE6_SOUND.md** for the 2A03 mapping, verification and residuals.

---

Lead verification (2026-12-15, step 4e): the sound validator was re-run by the lead twice on
the host - exit 0, byte-identical output, 0 mismatches over 88,284 sound-state bytes
($3084/$3085/$30B2/$3012 x 22,071 frames), 100.0000% agreement; 122 boom events = 48 hits +
74 records = 4b's collision set; report-only POKEY schedule totals printed. Accepted.
Step 4 is complete: 4a spawn/RNG, 4b collision/scoring, 4c movement/row-scroll, 4d
round/mode/timer flow, 4e sound state - all host-validated on the 11 goldens with 0
mismatches (run: `python tools/spawn_validate.py`, `collision_validate.py`,
`movement_validate.py`, `flow_validate.py`, `sound_validate.py`).
