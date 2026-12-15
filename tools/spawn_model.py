"""Seawolf II — target spawn/progression state machine (Stage 1 step 4a).

Models the target subsystem of the deferred VBI ($0965) that produces the
per-frame target state bytes $3045-$3062 (three slots, 10 bytes each):

    offset  field    meaning                                        set/cleared by
    +0      occ      slot occupied ($3045+s): 0=empty, 1=live      spawn INC / despawn STA 0
    +3      type     target type ($3048+s): 1-7 live, 8/9/$A        hit / explosion INC /
                     exploding, 0 empty                                  despawn STA 0
    +6      aux      move-phase counter ($304B+s)                  spawn 0; movement loop
    +9      e4e      move period = TYPE_DELAY[type] ($304E+s)      spawn (table $15DD)
    +12     dir      move direction byte ($3051+s): $01/$FF        spawn (table $15E7 /
                     (0 when hit/empty)                                sign flip / hit STA 0)
    +15     ctr      move-frame counter ($3054+s)                  spawn 0; +1 per move
                                                                   frame; despawn at $C0
    +18     timer    explosion timer ($3057+s)                     hit STA 8; explosion
                                                                   loop; NOT cleared by
                                                                   spawn (residual!)
    +21..29 $305A-$3062 explosion-record tail - NOT target state. The
             collision playfield-explosion path writes $305A+s / $3062+s
             (s = shot slot, Y reloaded from $30AA at $0D02); the blit
             end-of-life path clears $305A+s / $3062+s ($133C/$133F). Owned
             by the shot/explosion (collision) subsystem, which is a separate
             task; this model leaves these bytes 0 and spawn_validate.py
             reports them separately as RANGE_B (hard zero-check when no
             fire is pressed).

VBI ordering modelled here (addresses [V-stat]):
  1. $30A5 special-flag countdown            ($0A0C-$0A28)
  2. target movement/despawn loop, slots 2->0 ($0AD7-$0B17)
  3. spawn cadence gate + presentation block ($0B19-$0BFB)  [see note below]
  4. spawn attempts, slots 2->1->0, at most one spawn ($0C00-$0CBE)
  5. [collision scan $0CC7-$0D76 — separate subsystem; hits are injected via
     the ``hit_probe`` callback so this module stays spawn/progression-only]
  6. explosion animation timers, slots 0..2  ($0DC6-$0DFB; X=3 iteration is a
     harmless no-op because $304B (aux) is always < 8)
  7. boat drift etc. — outside this module's scope

NOTE (correction, [V-stat]+[V-live]): the $14 cadence gate at $0B19 does NOT
throttle spawning. On gate failure the code ``JMP $0C00`` — directly into the
spawn attempts. The gate only selects the $0B36 presentation block ($307A
toggle, $307B demo-scroll phase, $30B0/$30B1, $CA-$CD rank pointers, row-scroll
counter updates). Spawn attempts run on every VBI that reaches $0C00, in both
attract and play; the only spawn throttle is the POKEY ``>= $FC`` gate (S1).
The presentation block is modelled here only for completeness (it does not
touch $3045-$3062); ``frame14`` is therefore optional and affects nothing in
the compared region.

Tables (from ``assets/atari/extracted/mem_0400_3BFF.bin``, base $0400):
  $15DD TYPE_DELAY[type] = 00 01 01 01 01 00 00 01   (types 5/6 move every
         frame, others every 2nd frame)
  $15E7 TYPE_DIR[type]   = 00 FF 01 FF 01 FF 01 01
  $15D4 row offsets (DL patching, not needed for $3045-$3062)

Spawn/despawn residual rules ([V-stat], verified per-field in validation):
  spawn ($0C5F-$0C8E):        occ=1, type, e4e=TYPE_DELAY, aux=0, ctr=0,
                              dir=TYPE_DIR (type 7: S4 sign read may flip dir
                              to $FF); timer NOT touched (residual persists);
                              $30A5=$20 only for type 7 in play mode.
  natural despawn ($0B08):    clears occ, type, dir, ctr; keeps aux/e4e/timer.
  explosion despawn ($136D
  via $0DEF, type reached $0B): clears occ, type, dir (+ $3008 scroll, outside
                              the region); keeps aux/e4e/ctr; timer is 0 at
                              that point by construction.
  hit (collision $0D2B-$0D62): type=8, dir=0, timer=8 (the explosion loop in
                              the same VBI decrements timer to 7).

RNG protocol: the ``rng`` object must provide ``gate_byte()``, ``type_byte()``,
``special_byte()``, ``sign_byte()`` (one $D20A read each) plus the static
semantics helpers used by the validator (see rng_model.py).
"""

from __future__ import annotations

# --- tables (addresses in docstring) --------------------------------------
TYPE_DELAY = (0x00, 0x01, 0x01, 0x01, 0x01, 0x00, 0x00, 0x01)   # $15DD
TYPE_DIR   = (0x00, 0xFF, 0x01, 0xFF, 0x01, 0xFF, 0x01, 0x01)   # $15E7
ROW_OFF    = (0x0A, 0x10, 0x16, 0x1C, 0x22, 0x28, 0x32, 0x32)   # $15D4 (reference)

DESPAWN_CTR = 0xC0        # $0B04 CMP #$C0 (despawn when ctr >= 192)
TYPE_HIT    = 0x08        # $0D32/$0D60 hit animation start
TYPE_BANG   = 0x0B        # $0DE8 CMP #$0B -> despawn via $136D
SPECIAL_FLAG_INIT = 0x20  # $0C44 LDA #$20 / STA $30A5

REGION_LEN = 30           # $3045-$3062 inclusive


def tables_from_image(path: str = "assets/atari/extracted/mem_0400_3BFF.bin"):
    """Re-read the three tables from the extracted image and assert they
    match the hardcoded values (self-check; run by spawn_validate.py)."""
    import os
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        img = fh.read()

    def rd(addr, n):
        off = addr - 0x400
        return tuple(img[off:off + n])

    ok = (rd(0x15DD, 8) == TYPE_DELAY and rd(0x15E7, 8) == TYPE_DIR
          and rd(0x15D4, 8) == ROW_OFF)
    return ok


class Slot:
    """One target slot ($3045+s ... $3057+s)."""

    __slots__ = ("occ", "type", "aux", "e4e", "dir", "ctr", "timer")

    def __init__(self):
        self.occ = 0
        self.type = 0
        self.aux = 0
        self.e4e = 0
        self.dir = 0
        self.ctr = 0
        self.timer = 0

    def load(self, occ, type_, aux, e4e, dir_, ctr, timer):
        self.occ, self.type, self.aux = occ, type_, aux
        self.e4e, self.dir, self.ctr, self.timer = e4e, dir_, ctr, timer

    def values(self):
        return (self.occ, self.type, self.aux, self.e4e,
                self.dir, self.ctr, self.timer)

    def despawn_natural(self):
        """$0B08-$0B13: clear occ/type/dir/ctr; keep aux/e4e/timer (residual)."""
        self.occ = 0
        self.type = 0
        self.dir = 0
        self.ctr = 0

    def despawn_explosion(self):
        """$136D (called from $0DEF): clear occ/type/dir (+$3008 scroll,
        outside the region); keep aux/e4e/ctr; timer is 0 at this point."""
        self.occ = 0
        self.type = 0
        self.dir = 0

    def apply_hit(self):
        """Collision handler $0D2B-$0D62 side effects on the target:
        type := 8, dir := 0, timer := 8 (the explosion loop of the same VBI
        then decrements timer to 7). Score/shot/SFX side effects belong to
        the collision subsystem and are outside this region."""
        self.type = TYPE_HIT
        self.dir = 0x00
        self.timer = 0x08


class SpawnModel:
    """Per-VBI spawn/progression state machine.

    Parameters
    ----------
    rng : object with gate_byte()/type_byte()/special_byte()/sign_byte()
    region : optional initial 30-byte $3045-$3062 image (e.g. taken from a
        golden trace frame 0); otherwise the model starts empty.
    special : initial $30A5 value (default 0).
    """

    def __init__(self, rng, region=None, special=0):
        self.rng = rng
        self.slots = [Slot() for _ in range(3)]
        if region is not None:
            assert len(region) == REGION_LEN
            for s in range(3):
                self.slots[s].load(region[s], region[3 + s], region[6 + s],
                                    region[9 + s], region[12 + s],
                                    region[15 + s], region[18 + s])
        self.special = special          # $30A5
        # presentation side-state (not part of $3045-$3062; kept for
        # completeness of the $0B36-$0BFB block)
        self.t307a = 0
        self.t307b = 0x9F               # $06B7 init
        self.t30b0 = 0
        self.t30b1 = 0
        self.level_ptrs = None         # ($CA,$CB,$CC,$CD) when gate passed
        self.violations: list[str] = []

    # ------------------------------------------------------------------ API
    def reset(self):
        """Full block clear (INIT_SHARED $063D-$0650 semantics for this
        region): slots empty, $30A5=0. Presentation bytes keep Atari init
        values ($307B=$9F, others 0)."""
        for sl in self.slots:
            sl.__init__()
        self.special = 0
        self.t30b0 = 0
        self.t30b1 = 0

    def region(self) -> list[int]:
        """The 30 bytes $3045-$3062 as observed post-VBI."""
        b = [0] * REGION_LEN
        for s in range(3):
            v = self.slots[s].values()
            b[s] = v[0]          # occ      $3045+s
            b[3 + s] = v[1]      # type     $3048+s
            b[6 + s] = v[2]      # aux      $304B+s
            b[9 + s] = v[3]      # e4e      $304E+s
            b[12 + s] = v[4]     # dir      $3051+s
            b[15 + s] = v[5]     # ctr      $3054+s
            b[18 + s] = v[6]     # timer    $3057+s
            # b[21..29] = $305A-$3062: explosion-record area owned by the
            # shot/explosion (collision) subsystem; stays 0 here (RANGE_B in
            # the validator reports it separately).
        return b

    def occupied(self) -> bool:
        return any(sl.occ for sl in self.slots)

    # ------------------------------------------------------------------ step
    def step(self, mode: int, level: int, timer_sec: int,
             vbi_active: bool = True, frame14: int | None = None,
             hit_probe=None) -> list[int]:
        """Advance one VBI. Returns the post-VBI $3045-$3062 image.

        mode       $04C6 (1=attract, 0=play)
        level      $04CE (0=ADMIRAL, 1=ENSIGN) — only feeds the presentation
                   cadence gate, which does not affect $3045-$3062
        timer_sec  $3087 BCD seconds — gates the slot-1 special attempt
        vbi_active False when the VBI exited early (console-key wait: the
                   $09E8 ``$02FC==$0A`` path or the START early-exit $09E5);
                   then NOTHING runs and the region is unchanged.
        frame14    optional $14 value; drives only the presentation block
        hit_probe  optional callable(slot_index)->bool; consulted after the
                   spawn phase: True = the collision subsystem marked this
                   slot hit in this VBI (injected so this module stays
                   spawn-only; the validator derives it from the traces).
        """
        if not vbi_active:
            return self.region()

        # 1) $30A5 countdown ($0A0C-$0A28). At 0 the DL-restore write happens
        #    ($054C-$054F := 42 96 26 82) — outside this region.
        if self.special:
            self.special -= 1

        # 2) movement / natural despawn ($0AD7-$0B17), slots 2 -> 0
        for s in (2, 1, 0):
            sl = self.slots[s]
            if sl.occ == 0:
                continue
            if sl.aux == 0:
                sl.aux = sl.e4e          # $0AF2 (copy $304E -> $304B)
                sl.ctr += 1             # $0AFB-$0B01
                if sl.ctr >= DESPAWN_CTR:   # $0B04 CMP #$C0 / BCC
                    sl.despawn_natural()   # $0B08-$0B13
            else:
                sl.aux -= 1             # $0AE3-$0AE9

        # 3) cadence gate + presentation block ($0B19-$0BFB).
        #    NOTE: gate failure does NOT skip spawning — both paths reach
        #    $0C00. The gate only runs the $0B36 presentation block.
        gate_pass = False
        if mode == 0 and frame14 is not None:
            mask = 7 if level else 3
            gate_pass = (frame14 & mask) == 0
        if gate_pass:
            self._presentation(level)

        # 4) spawn attempts ($0C00-$0CBE): slots 2 -> 1 -> 0, one spawn max
        for x in (2, 1, 0):
            sl = self.slots[x]
            if sl.occ != 0:
                continue                        # $0C07/$0C0A: occupied -> next
            gate = self.rng.gate_byte()        # S1 $0C0F
            if not self._gate_ok(gate):
                continue                        # $0C14/$0C16: < $FC -> next
            if x == 1:
                sp = self.rng.special_byte()   # S3 $0C30
                if self._special_set(sp):
                    if timer_sec & 3:
                        continue                # $0C38-$0C3C: no spawn, no S2
                    typ = 7                     # $0C5D LDA #$07
                else:
                    typ = self._type_or_skip()  # S2 via $0C1D (BPL $0C1D)
                    if typ is None:
                        continue
            else:
                typ = self._type_or_skip()      # S2 $0C1D
                if typ is None:
                    continue
            self._spawn(x, typ, mode)
            break                               # $0CBE JMP $0CC7: one/VBI

        # 5) collision hits (injected; see hit_probe)
        if hit_probe is not None:
            for s in (0, 1, 2):
                if hit_probe(s):
                    self.slots[s].apply_hit()

        # 6) explosion timers ($0DC6-$0DFB), slots 0..2
        for s in (0, 1, 2):
            sl = self.slots[s]
            if sl.type < TYPE_HIT:
                continue
            if sl.timer == 8:
                pass        # $0DD7 JSR $139E glyph refresh — display only
            sl.timer -= 1                       # $0DDD DEC $3057
            if sl.timer == 0:
                sl.type += 1                    # $0DE2 INC $3048
                if sl.type == TYPE_BANG:        # $0DE8 CMP #$0B
                    sl.despawn_explosion()      # $0DEF JSR $136D
                else:
                    sl.timer = 8                # $0DF5 STA $3057

        return self.region()

    # ------------------------------------------------------------- helpers
    @staticmethod
    def _gate_ok(byte: int) -> bool:
        return byte >= 0xFC                     # $0C12 CMP #$FC / $0C14 BCS

    @staticmethod
    def _special_set(byte: int) -> bool:
        return bool(byte & 0x80)                # $0C33 BPL

    def _type_or_skip(self):
        """S2 read + reject rules; returns type or None (no spawn)."""
        t = self.rng.type_byte() & 7            # $0C20 AND #$07
        if t == 0:                              # $0C22 BNE not taken -> skip
            return None
        if t == 7:                              # $0C27/$0C29: normal path
            return None                         # rejects 7 (special only)
        return t

    def _spawn(self, x: int, typ: int, mode: int):
        sl = self.slots[x]
        sl.occ = 1                              # $0C65 INC $3045,X (0 -> 1)
        sl.type = typ                          # $0C62 STA $3048,X
        sl.e4e = TYPE_DELAY[typ]               # $0C69-$0C6C ($15DD)
        sl.aux = 0                             # $0C74
        sl.ctr = 0                             # $0C77
        sl.dir = TYPE_DIR[typ]                 # $0C7A-$0C7D ($15E7)
        # NOTE: sl.timer deliberately NOT cleared — residual persists [V-stat]
        if typ == 7:
            sign = self.rng.sign_byte()        # S4 $0C87
            if sign & 0x80:                    # $0C8A BPL / $0C8C LDA #$FF
                sl.dir = 0xFF                  # $0C8E STA $3051,X
        if typ == 7 and mode == 0:
            self.special = SPECIAL_FLAG_INIT   # $0C44-$0C46 STA $30A5
            # ($0C49-$0C5A DL writes $054C-$054F — outside this region)
        if not (1 <= typ <= 7):
            self.violations.append(f"spawn with illegal type {typ}")

    def _presentation(self, level: int):
        """$0B36-$0BFB: runs only on cadence-gate pass frames (play mode).
        Touches $307A/$307B/$30B0/$30B1/$CA-$CD and the row-scroll counters —
        none of which are in $3045-$3062; kept for completeness."""
        # $0B36-$0B46: three $1277 scroll-helper calls (rows 3/4/5)
        # $0B49-$0B53: $307A bit0 toggle; 0 -> skip to spawn attempts
        self.t307a ^= 1
        if self.t307a == 0:
            return
        # $0B58-$0B5B: $307B decrement phase
        self.t307b = (self.t307b - 1) & 0xFF
        if self.t307b == 0x10:                 # $0B5E-$0B88: rank pointers
            if level:
                self.level_ptrs = (0xC6, 0x16, 0x2E, 0x2D)   # $0B67-$0B77
            else:
                self.level_ptrs = (0x26, 0x76, 0x2D, 0x2D)   # $0B7A-$0B88
        if self.t307b == 0x02:                 # $0B8D-$0B93
            self.t30b1 = 1
        if self.t307b == 0xFF:                 # $0B99-$0BFD: DL shuffle
            self.t307b = 0x4F                  # $0B9D-$0B9F
            self.t30b0 = 1                     # $0BFB-$0BFD