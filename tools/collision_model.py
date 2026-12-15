"""Seawolf II — shot/explosion COLLISION + SCORING state machine (Stage 1 step 4b).

Models the shot subsystem of the deferred VBI ($0965) that the spawn model
(step 4a) leaves to this task:

  * shot lifecycle ....... $3023-$302A (life), $302B-$3032 (X), fire path
                           $0E40-$0EAB, decay $0EAD-$0EE7
  * reload/ammo/cooldown . $303F-$3044
  * collision scan ....... $0CC7-$0D76 (row-band bucket $1F5A, latch gate
                           $3095-$309C, target-slot selection, boundary rules)
  * hit bookkeeping ...... type->8 / dir->0 / timer->8 on the target (applied
                           through the target objects), score BCD add
                           $04C0-$04C5 via table $11D5, $3085 explosion SFX,
                           shot-slot consumption
  * explosion records .... $305A-$3079 (four 8-byte arrays indexed by shot
                           slot), blit/end-of-life loop $0D7E-$0DC3
  * SFX counters ......... $3084 (shot) / $3085 (explosion), decremented on
                           odd-$14 frames ($0EE9-$0F18)

VBI ordering implemented here (addresses from docs/atari_disasm_0400.txt):
  1. shot shadow copy   $3013+slot <- $3023+slot        ($0A8C block, before
                                                         the target movement)
  2. collision scan     $0CC7-$0D76                     (after the spawn loop
                                                         $0C00-$0CBE)
  3. explosion blit     $0D7E-$0DC3 / $12E3
  4. (explosion timers  $0DC6-$0DFB — SpawnModel's job, step 4a)
  5. fire path          $0E40-$0EAB
  6. shot decay         $0EAD-$0EE7
  7. SFX counters       $0EE9-$0F18

The hardware collision latch $3095-$309C is an INPUT (``latch``): it is a copy
of GTIA $D000-$D007 taken at $09B8 after the playfield/missile collision
latches of the previous displayed frame (HITCLR $D01E at $09C3). Register map
[Altirra Hardware Reference Manual, GTIA section]: $D000-$D003 read as
M0PF-M3PF (missile-vs-playfield) and $D004-$D007 read as P0PF-P3PF
(player-vs-playfield); the write-only counterparts are HPOSP0-3 / HPOSM0-3.
The game writes HPOSM0-3 from the P0 shot X ($302B-$302E, $0A2C loop) and
HPOSP0-3 from the P1 shot X ($302F-$3032, DLI band 4, $1462) — i.e. shot slots
0-3 are drawn as missiles M0-M3 and slots 4-7 as players P0-P3, which is why
one 8-entry latch array covers all eight shot slots. The *values* are generated
by the display hardware and are NOT derivable from RAM state; the validator
feeds the traced bytes (see docs/atari_models.md, scope exclusions).

Nothing here reads POKEY RANDOM: the shot/fire path contains no $D20A read
(whole-image scan — the four call sites are all in the spawn path).
"""

from __future__ import annotations

# --- constants (address of the instruction that sets/tests them) -------------
LIFE_INIT = 0xAC           # $0E94 LDA #$AC / STA $3023,Y
COOLDOWN_INIT = 0x20       # $0E6B LDA #$20 / STA $3043,X
RELOAD_LOCK = 0x98         # $0E7D LDA #$98 / STA $303F,X
SFX_SHOT = 0x1F            # $0E99 LDA #$1F / STA $3084
SFX_BOOM = 0x20            # $0D73 LDA #$20 / STA $3085
DECAY_CLEAR = 0x40         # $0ED7 CMP #$40 -> life below this is cleared
DECAY_HI = 0x90            # $0EC0 CMP #$90 -> no +1 wobble above
DECAY_MID = 0x68           # $0EC7 CMP #$68 -> no parity wobble above
SCAN_GUARD = 0x9E          # $0CD7 CMP #$9E -> shot too young, skip
BUCKET_TABLE = (0x40, 0x50, 0x60, 0x70, 0x80, 0x90)      # $1F5A..$1F5F
SCORE_TABLE = (0x00, 0x01, 0x01, 0x03, 0x03, 0x05, 0x05, 0x10)  # $11D5..$11DC
ROW_OFF = (0x0A, 0x10, 0x16, 0x1C, 0x22, 0x28, 0x32, 0x32)      # $15D4
REC_INIT = 0x10            # $0D1F LDA #$10 / STA $3072,Y
SLOT_TABLE = tuple(range(8))   # $1F8F..$1F96 identity (slot alloc)
REC_ROW_STEP = 0x28        # $0DA4/$0DB4 +/- $28 per second blit frame

SHOT_SLOTS = 8
PLAYERS = 2


def tables_from_image(path: str = "assets/atari/extracted/mem_0400_3BFF.bin"):
    """Self-check: re-read the tables this model hardcodes from the extracted
    $0400-$3BFF image (same pattern as spawn_model.tables_from_image)."""
    import os
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        img = fh.read()

    def rd(addr, n):
        off = addr - 0x400
        return tuple(img[off:off + n])

    ok = (rd(0x1F5A, 6) == BUCKET_TABLE
          and rd(0x11D5, 8) == SCORE_TABLE
          and rd(0x15D4, 8) == ROW_OFF
          and rd(0x1F8F, 8) == SLOT_TABLE)
    return ok


def bcd_add(a: int, b: int, cin: int = 0):
    """6502 SED-mode ADC for valid BCD bytes. Returns (result_byte, carry).

    Matches the hardware: binary sum, +6 decimal adjust when the low nibbles
    (plus carry-in) exceed 9, and the carry-out set only when the *result*
    exceeds $99 (not when the low nibble overflows).
    """
    s = a + b + cin
    if (a & 0x0F) + (b & 0x0F) + cin > 9:
        s += 6
    carry = 0
    if s > 0x99:
        s = (s + 0x60) & 0xFF
        carry = 1
    return s & 0xFF, carry


class CollisionModel:
    """Per-VBI shot/collision/scoring state machine.

    Target side effects go through the ``targets`` argument of :meth:`step`:
    a sequence of three objects with mutable ``type``/``dir``/``timer``
    attributes (``spawn_model.Slot`` satisfies this; the model writes
    ``type=8``, ``dir=0``, ``timer=8`` exactly like `$0D32-$0D62`).
    """

    def __init__(self, blk: bytes | None = None, osr: bytes | None = None):
        self.life = [0] * SHOT_SLOTS          # $3023-$302A
        self.shot_x = [0] * SHOT_SLOTS        # $302B-$3032
        self.shadow = [0] * SHOT_SLOTS        # $3013-$301A
        self.reload = [0] * PLAYERS           # $303F-$3040
        self.ammo = [0] * PLAYERS             # $3041-$3042
        self.cooldown = [0] * PLAYERS         # $3043-$3044
        self.rec_lo = [0] * SHOT_SLOTS        # $305A-$3061
        self.rec_hi = [0] * SHOT_SLOTS        # $3062-$3069
        self.rec_bucket = [0] * SHOT_SLOTS    # $306A-$3071
        self.rec_life = [0] * SHOT_SLOTS      # $3072-$3079
        self.sfx_shot = 0                     # $3084
        self.sfx_boom = 0                     # $3085
        self.score = [0] * 6                  # $04C0-$04C5
        self.scratch93 = [0] * 2              # $3093-$3094 (write-only)
        self.events: list[dict] = []         # per-frame record of scans
        if blk is not None:
            self.load(blk, osr)

    # ------------------------------------------------------------------ load
    def load(self, blk: bytes, osr: bytes | None = None):
        """Initialise from a golden frame (blk = $3000 block, osr = $04C0)."""
        self.life = list(blk[0x23:0x2B])
        self.shot_x = list(blk[0x2B:0x33])
        self.shadow = list(blk[0x13:0x1B])
        self.reload = [blk[0x3F], blk[0x40]]
        self.ammo = [blk[0x41], blk[0x42]]
        self.cooldown = [blk[0x43], blk[0x44]]
        self.rec_lo = list(blk[0x5A:0x62])
        self.rec_hi = list(blk[0x62:0x6A])
        self.rec_bucket = list(blk[0x6A:0x72])
        self.rec_life = list(blk[0x72:0x7A])
        self.sfx_shot = blk[0x84]
        self.sfx_boom = blk[0x85]
        if osr is not None:
            self.score = list(osr[0:6])

    def reset(self):
        """INIT_SHARED semantics for this subsystem ($063D-$0650 block clear +
        the fire-path re-init): shots gone, guns ready, no explosion records."""
        self.life = [0] * SHOT_SLOTS
        self.shot_x = [0] * SHOT_SLOTS
        self.shadow = [0] * SHOT_SLOTS
        self.reload = [0] * PLAYERS
        self.ammo = [0] * PLAYERS
        self.cooldown = [0] * PLAYERS
        self.rec_lo = [0] * SHOT_SLOTS
        self.rec_hi = [0] * SHOT_SLOTS
        self.rec_bucket = [0] * SHOT_SLOTS
        self.rec_life = [0] * SHOT_SLOTS
        self.sfx_shot = 0
        self.sfx_boom = 0
        self.scratch93 = [0] * 2

    # ------------------------------------------------------- VBI phase 1
    def shadow_update(self):
        """$0A8C block: $3013+slot <- $3023+slot (the collision scan reads the
        *previous* frame's life through this copy)."""
        for s in range(SHOT_SLOTS):
            self.shadow[s] = self.life[s]

    # ------------------------------------------------------- VBI phase 2
    def scan(self, latch: bytes, targets, disp: bytes | None = None):
        """Collision scan $0CC7-$0D76.

        latch    8 bytes $3095-$309C (hardware collision copy for this frame)
        targets  3 objects with .type/.dir/.timer (target slots)
        disp     optional $0500 block; when given, the explosion-record pointer
                 is computed from $051F/$0520 (else the record pointers are
                 left 0 and reported as such)
        Returns the list of events [(shot_slot, kind, target_slot), ...].
        """
        events = []
        for x in range(SHOT_SLOTS - 1, -1, -1):          # LDX #$07 / DEX loop
            if latch[x] == 0:                            # $0CC9/$0CCC
                continue
            v = self.shadow[x] + 4                       # $0CD1-$0CD5
            if v >= SCAN_GUARD:                         # $0CD7/$0CD9
                continue
            y = self._bucket(v)
            if y < 0:                                   # $0CE8
                continue
            if y < 3:                                   # $0CEB/$0CED -> hit path
                if targets[y].type >= 0x08:            # $0D2B-$0D30
                    continue
                self._hit(x, y, targets)
                events.append((x, "hit", y))
            else:                                       # $0CEF-$0D24 record path
                if not (latch[x] & 0x08):              # $0CF2/$0CF4
                    continue
                self._record(x, y, disp)
                events.append((x, "record", y))
        self.events.append({"scan": list(events)})
        return events

    @staticmethod
    def _bucket(v: int) -> int:
        """$0CDE-$0CE6: largest-index-first search over $1F5A; -1 = no band."""
        for y in range(5, -1, -1):
            if v >= BUCKET_TABLE[y]:
                return y
        return -1

    def _hit(self, x: int, y: int, targets):
        """$0D32-$0D75: target <- hit + score + consume shot + boom SFX."""
        t = targets[y]
        t.timer = 0x08                                # $0D34 STA $3057,Y
        t.dir = 0x00                                 # $0D39 STA $3051,Y
        # score: BCD add SCORE_TABLE[type] into the player's low byte
        delta = SCORE_TABLE[t.type]                  # $0D45-$0D49
        player = (x >> 2) & 1                        # $0D3F-$0D42
        lo, carry = bcd_add(self.score[2 + player], delta)
        self.score[2 + player] = lo                 # $0D54
        hi, _ = bcd_add(self.score[player], 0, carry)
        self.score[player] = hi                     # $0D5C
        t.type = 0x08                               # $0D62 STA $3048,Y
        self._consume(x)
        self.sfx_boom = SFX_BOOM                    # $0D75 STA $3085

    def _record(self, x: int, y: int, disp: bytes | None):
        """$0CF6-$0D24: playfield-explosion record for shot slot x, bucket y."""
        if disp is not None:
            off = ROW_OFF[y]
            delta = ((self.shot_x[x] - 0x20) & 0xFF) >> 2      # $0D06-$0D09
            lo = (disp[0x1F + off] + delta) & 0xFF             # $0D0B/$0D0E
            carry = 1 if (disp[0x1F + off] + delta) > 0xFF else 0
            hi = (disp[0x20 + off] + carry) & 0xFF             # $0D11/$0D16
        else:
            lo = hi = 0
        self.rec_lo[x] = lo                                  # $0D0E
        self.rec_hi[x] = hi                                  # $0D16
        self.rec_bucket[x] = y                               # $0D1C
        self.rec_life[x] = REC_INIT                          # $0D21
        self._consume(x)
        self.sfx_boom = SFX_BOOM                             # $0D75

    def _consume(self, x: int):
        """$0D68-$0D70: clear the shot slot (life, X, hardware missile X)."""
        self.shot_x[x] = 0
        self.life[x] = 0

    # ------------------------------------------------------- VBI phase 3
    def blit(self):
        """Explosion-record blit/end-of-life loop $0D7E-$0DC3 (+ $12E3)."""
        for x in range(SHOT_SLOTS - 1, -1, -1):             # LDX #$07 / DEX
            if (self.rec_lo[x] | self.rec_hi[x]) == 0:      # $0D80/$0D86
                continue
            self._draw(x, self.rec_lo[x] - 2)               # $0D97 JSR $12E3
            if self.rec_bucket[x] == 4:                     # $0D9A/$0D9D
                ptr = (self.rec_lo[x] - 2 + REC_ROW_STEP) & 0xFFFF
            else:
                ptr = (self.rec_lo[x] - 2 - REC_ROW_STEP) & 0xFFFF
            self._draw(x, ptr)                              # $0DBE JSR $12E3

    def _draw(self, x: int, ptr):
        """$12E3: one explosion frame; at counter 0 the record is cleared."""
        if self.rec_life[x] == 0:                           # $12E3/$12E6
            self.rec_lo[x] = 0                              # $133C
            self.rec_hi[x] = 0                              # $133F
            return
        self.rec_life[x] -= 1                               # $12E8
        # (the glyph bytes written to ($C4) are display-only; not modelled)

    # ------------------------------------------------------- VBI phase 5
    def fire(self, playersel: int, fire_ports, boat_x, active=(True, True)):
        """Fire path $0E40-$0EAB.

        playersel  $04C7 (0 = one player, 1 = two players)
        fire_ports sequence indexed by X (0 = port 0, 1 = port 1), True =
                   button down ($0284+X == 0 in the image)
        boat_x     sequence indexed by X: $308D (P0) / $308E (P1)
        active     $30A8/$30A9 player-active flags ($0E4B/$0E4E gate)
        """
        for x in range(playersel, -1, -1):                 # LDX $04C7 / DEX
            if not active[x]:
                continue
            if self.cooldown[x] != 0:                      # $0E50/$0E53
                self.cooldown[x] -= 1                      # $0E55
                continue
            if self.reload[x] != 0:                        # $0E5B/$0E5E
                self.reload[x] -= 1                        # $0E60
                continue
            if not fire_ports[x]:                          # $0E66/$0E69
                continue
            self.cooldown[x] = COOLDOWN_INIT               # $0E6B/$0E6D
            self.ammo[x] = (self.ammo[x] - 1) & 0x03       # $0E70-$0E78
            if self.ammo[x] == 0:                          # $0E7B/$0E7D
                self.reload[x] = RELOAD_LOCK               # $0E7F
            slot = SLOT_TABLE[(x << 2) | self.ammo[x]]     # $0E82-$0E8A
            self.shot_x[slot] = boat_x[x]                  # $0E8E-$0E91
            self.life[slot] = LIFE_INIT                    # $0E94/$0E96
            self.sfx_shot = SFX_SHOT                       # $0E99/$0E9B
            if self.ammo[x] == 3:                          # $0E9E-$0EA7
                self.scratch93[x] = 1

    # ------------------------------------------------------- VBI phase 6
    def decay(self, parity_odd: bool):
        """Shot life decay $0EAD-$0EE7: -2/frame with the $14-parity wobble,
        cleared below $40.  $0EC7 ``CMP #$68`` tests the value *before* the
        $0EC4 ``INC`` (CMP does not update A), so the wobble band is selected
        on the decremented value.  ``parity_odd`` = `$14 & 1`."""
        self.parity_odd = parity_odd
        for s in range(SHOT_SLOTS - 1, -1, -1):            # LDX #$07 / DEX
            if self.life[s] == 0:                          # $0EB2/$0EB5
                continue
            v0 = self.life[s] - 2                         # $0EB7/$0EBA
            if v0 >= DECAY_HI:                            # $0EC0/$0EC2
                self.life[s] = v0
                continue
            v = v0 + 1                                    # $0EC4 INC
            if v0 >= DECAY_MID:                           # $0EC7 (A = v0)
                self.life[s] = v
                continue
            if self.parity_odd:                           # $0ECB-$0ED1
                v += 1
            if v >= DECAY_CLEAR:                          # $0ED7/$0ED9
                self.life[s] = v
                continue
            self.life[s] = 0                              # $0EDD
            self.shot_x[s] = 0                            # $0EE0

    # ------------------------------------------------------- VBI phase 7
    def sfx(self, parity_odd: bool):
        """SFX counters $0EE9-$0F18: only on odd-$14 frames."""
        if not parity_odd:
            return
        if self.sfx_shot:                                  # $0EEF/$0EF4
            self.sfx_shot -= 1
        if self.sfx_boom:                                  # $0F04/$0F09
            self.sfx_boom -= 1

    # ------------------------------------------------------------- helpers
    #: `$14 & 1` of the frame being processed (set by decay/sfx/step)
    parity_odd = False

    def step(self, *, targets, latch, disp=None, playersel=0,
             fire_ports=(False, False), boat_x=(0x60, 0xA0),
             active=(True, True), parity_odd=False):
        """Full one-VBI pass (shadow -> scan -> blit -> fire -> decay -> sfx).

        The validator drives the phases itself around the spawn model's
        ``hit_probe`` point; this convenience method is for standalone use.
        """
        self.shadow_update()
        events = self.scan(latch, targets, disp)
        self.blit()
        self.fire(playersel, fire_ports, boat_x, active)
        self.decay(parity_odd)
        self.sfx(parity_odd)
        return events

    # ------------------------------------------------------------- views
    def region_blk(self) -> dict:
        """Dict address -> value for every byte this model owns (diagnostics)."""
        out = {}
        for s in range(SHOT_SLOTS):
            out[0x3013 + s] = self.shadow[s]
            out[0x3023 + s] = self.life[s]
            out[0x302B + s] = self.shot_x[s]
        for p in range(PLAYERS):
            out[0x303F + p] = self.reload[p]
            out[0x3041 + p] = self.ammo[p]
            out[0x3043 + p] = self.cooldown[p]
        for s in range(SHOT_SLOTS):
            out[0x305A + s] = self.rec_lo[s]
            out[0x3062 + s] = self.rec_hi[s]
            out[0x306A + s] = self.rec_bucket[s]
            out[0x3072 + s] = self.rec_life[s]
        out[0x3084] = self.sfx_shot
        out[0x3085] = self.sfx_boom
        return out

    def score_region(self) -> list:
        return list(self.score)