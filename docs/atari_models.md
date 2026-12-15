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

Open items handed forward: collision/shot subsystem model (uses the
`hit_probe` injection contract defined here); sound channel-4 special-target
tone; DL/screen rendering of target rows (needs the `$15D4`/`$2512` template
data + `$1277` scroll effects).
