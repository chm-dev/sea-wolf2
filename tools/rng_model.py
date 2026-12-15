"""Seawolf II — POKEY RANDOM ($D20A) model and spawn call-site RNG policy.

Stage 1 step 4 sub-task (a): RNG + target spawn/progression validated model.
Companion modules: ``spawn_model.py`` (state machine), ``spawn_validate.py``
(golden-trace validation). Evidence tags: [V-stat] disassembly
``docs/atari_disasm_0400.txt``, [V-live] golden traces ``tests/data/atari_trace_*.json``,
[H] hypothesis/assumption.

============================================================================
1. The four $D20A call sites (whole-image byte scan: exactly four ``LDA $D20A``)
============================================================================

All four reads are in the target-spawn path of the deferred VBI ($0965):

  site  addr     purpose                     test at the site            outcome
  ----  --------  --------------------------  --------------------------  ------------------------------
  S1    $0C0F     spawn gate (per empty      ``CMP #$FC`` / ``BCS``      pass iff byte >= $FC
                  slot, before any type)                                     (4/256 = 1/64 uniform)
  S2    $0C1D     target type choice         ``AND #$07``; reject 0 and  type in 1..6 (uniform),
                  (normal path; also slot-1        7 ($0C27/$0C29)        reject rate 2/8
                  fallback when S3 bit7 clear)
  S3    $0C30     special slot-1 test        ``BPL`` (bit 7)             bit7=0 -> fall back to S2;
                  (only when X==1, i.e. slot 1)                            bit7=1 -> special attempt:
                                                                            gated by ($3087 & 3)==0,
                                                                            then type := 7 fixed
  S4    $0C87     direction sign for type 7  ``BPL`` (bit 7)             bit7=0 -> keep table dir $01;
                  (only after a type-7 spawn)                              bit7=1 -> dir := $FF

Read consumption per spawn attempt (per empty slot, slots tried 2 -> 1 -> 0,
at most ONE spawn per VBI — $0CBE ``JMP $0CC7`` leaves the loop):
  * occupied slot            : 0 reads (BEQ at $0C0A not taken -> next slot)
  * empty slot, gate fails   : 1 read  (S1)
  * empty slot, gate passes,
    slot != 1                : 2 reads (S1 + S2; S2 may reject -> no spawn)
  * empty slot 1, S3 bit7=0  : 3 reads (S1 + S3 + S2)
  * empty slot 1, S3 bit7=1,
    ($3087&3)!=0             : 2 reads (S1 + S3; no spawn, no S2)
  * empty slot 1, S3 bit7=1,
    ($3087&3)==0             : 2 reads (S1 + S3; type 7 forced)
  * any type-7 spawn         : +1 read (S4)

[V-stat] $0C00-$0CC4; the "one spawn per VBI" and the read order above are
direct from the control flow (DEX loop $0CC1-$0CC4, JMP out at $0CBE).

============================================================================
2. The cadence gate does NOT gate spawning (correction)
============================================================================

The $14-based gate at $0B19-$0B33 (ADMIRAL ``$04CE==0``: ``($14 & 3) | $04C6``;
ENSIGN: ``($14 & 7) | $04C6``; BEQ -> $0B36) controls ONLY the presentation
block $0B36-$0BFB (row-scroll counter updates via $1277, the $307A toggle,
the $307B demo-scroll phase, $30B0/$30B1 and the $CA-$CD rank-pointer picks).
On gate FAILURE the code ``JMP $0C00`` — i.e. straight INTO the spawn-attempt
code. Spawn attempts therefore execute on every VBI that reaches $0C00 (play
and attract alike); the only spawn throttle is the S1 ``>= $FC`` gate.
[V-stat] $0B27/$0B33 both target $0C00; confirmed [V-live]: golden-trace
spawn frames lie on no fixed frame-index grid (all mod-4 residues occur),
while the $14-driven boat drift ($11BE: drift iff $14&$FF==0) is exact at
frame 198+256k over 6004 recorded frames (round_idle_expiry golden).
Consequence for the port: the NES frame counter may replace $14 for the
presentation cadence without affecting spawn timing; spawns are RNG-throttled
only. See docs/atari_models.md.

============================================================================
3. POKEY RANDOM hardware sequence — what is assumed and why it is not
   reproduced bit-exactly here
============================================================================

Facts (Altirra Hardware Reference Manual, "POKEY" chapter, virtualdub.com PDF;
and Atari hardware documentation in general):
  * POKEY's RANDOM ($D20A) returns the top 8 bits of a noise-generator LFSR
    that is either 9 or 17 bits wide, selected by AUDCTL ($D208) bit 7.
    This game zeroes AUDCTL at init ($062D ``STA $D208`` with A=0 [V-stat],
    and no other write to $D208 exists in the reachable image), so the
    17-bit mode is active for the whole session. [V-stat for the write;
    "never re-set" is a whole-image scan result, mark [V-stat].]
  * In 17-bit mode the manual gives the feedback polynomial as
    ``1 + x^12 + x^17`` (wording differs slightly between manual editions;
    the 9-bit mode is quoted as ``1 + x^4 + x^6`` / ``1 + x^4 + x^5``).
  * The register shifts right by ONE bit per machine cycle (1.79 MHz NTSC).
  * The bits read from $D20A are inverted relative to the internal register
    state (manual note); a read value of $00 identifies the all-ones... (the
    all-zero state is the unique invalid state).
  * [H] A1: exact tap positions/bit ordering of the shift-right implementation
    above (the manual gives the polynomial, not a bit-level reference
    implementation).
  * [H] A2: the power-on/reset initial state of the LFSR in Altirra.
  * [H] A3: the number of shift cycles elapsed between reset and the game's
    first $D20A read — i.e. the phase. Because the register shifts every
    machine cycle, the value returned by any read is a function of the total
    cycle count since reset: reproducing Altirra's exact byte sequence for
    this game would require a cycle-exact emulation of the whole game
    (VBI length, DLI positions, input timing, music loops...). That is out of
    scope and out of question for a NES port.
  * Consequence (gate G3, decided by the user/lead 2026-12-15): exact POKEY
    sequence reproduction is NOT required. The NES port uses an equivalent
    software generator that preserves the per-call-site odds/decisions below.
    The LFSR class shipped here is a structurally correct reference model
    (documented assumptions only), not a claim of bit-exactness.

Per-call-site odds with a uniform byte source (what an "equivalent generator"
must preserve):
  S1 gate:        P(pass) = 4/256 = 1/64 exactly (values $FC..$FF).
  S2 type:        P(accept) = 6/8 = 3/4; given accept, each of 1..6 equally
                  likely (1/6). (Equivalent: uniform draw from 1..6.)
  S3 special bit: P(bit7 set) = 1/2.
  S4 sign bit:    P(bit7 set) = 1/2 (dir $FF vs table $01).

Spawn probability per empty-slot VBI (uniform source, timer phase g =
P(($3087 & 3)==0)):
  slots 0/2: (1/64) * (3/4)              = 3/256        ~ 1.172 %
  slot 1:    (1/64) * (1/2 * 3/4 + 1/2 * g)
           = g=1/4 -> 1/128 ~ 0.78 %;  g=1 -> 1/64;  g=0 -> 3/256.
[V-live cross-check] golden-trace observed spawn/attempt ratios land in the
1/64..1/175 band per empty-slot-frame depending on scenario mix and sample
size (play_idle 1/72, round_idle_expiry 1/99, title_attract 1/64,
attract_timeout 1/130, play_fire 1/175) — consistent with the modelled
compound odds given Poisson noise; the validator recomputes this exactly.

============================================================================
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Call-site metadata (single source of truth for docs/validators)
# --------------------------------------------------------------------------

CALL_SITES = (
    # (id, address, purpose, test, accepted outcomes, uniform-source odds)
    ("S1", 0x0C0F, "spawn gate before type choice",
     "CMP #$FC / BCS", "byte >= $FC passes", "4/256 = 1/64"),
    ("S2", 0x0C1D, "target type (normal path)",
     "AND #$07; reject 0 and 7", "type in 1..6",
     "accept 6/8; uniform 1..6 given accept"),
    ("S3", 0x0C30, "special slot-1 test (X==1 only)",
     "BPL (bit 7)", "bit7=0 -> S2 fallback; bit7=1 -> special attempt "
     "gated by ($3087 & 3)==0, then type=7", "1/2"),
    ("S4", 0x0C87, "direction sign for type 7",
     "BPL (bit 7)", "bit7=0 -> dir=$01 (table); bit7=1 -> dir=$FF",
     "1/2"),
)

GATE_THRESHOLD = 0xFC          # $0C12 CMP #$FC
TYPE_REJECT = (0x00, 0x07)     # $0C22 BNE / $0C29: 0 and 7 rejected on S2

# --------------------------------------------------------------------------
# Reference 17-bit LFSR (structure-per-manual; NOT bit-exact vs Altirra)
# --------------------------------------------------------------------------

class Pokey17Lfsr:
    """Reference model of POKEY's 17-bit random LFSR. see module docstring
    section 3 for the assumption tags (A1..A3).

    Right-shifting 17-bit register, feedback polynomial taken from the
    Altirra Hardware Reference Manual 17-bit mode (1 + x^12 + x^17):
    the new MSB is XOR of the two tapped bits. ``read()`` returns the top
    8 bits, inverted per the manual's note about $D20A polarity [H/A1].
    The initial state and the number of pre-game shifts are unknown
    [H/A2, H/A3]; callers supply them when a phase-locked stream is wanted.
    """

    def __init__(self, state: int = 0x0ACE, invert_reads: bool = True):
        self.state = state & 0x1FFFF
        if self.state == 0:
            self.state = 1  # all-zero is the unique invalid LFSR state
        self.invert_reads = invert_reads

    def clock(self, n: int = 1) -> None:
        """Advance the register n machine cycles (1 bit per cycle)."""
        for _ in range(n):
            # taps for x^17 + x^12 + 1 in a right-shifting 17-bit register:
            # MSB_in = bit16 XOR bit11   [H/A1: tap-order assumption]
            fb = ((self.state >> 16) ^ (self.state >> 11)) & 1
            self.state = ((self.state >> 1) | (fb << 16)) & 0x1FFFF

    def read(self) -> int:
        """Top 8 bits of the register, inverted per the $D20A note."""
        top = (self.state >> 9) & 0xFF
        return (~top & 0xFF) if self.invert_reads else top

    def next_byte(self, cycles_between_reads: int = 0) -> int:
        """Convenience: advance ``cycles_between_reads`` then read."""
        self.clock(cycles_between_reads)
        return self.read()


# --------------------------------------------------------------------------
# RNG sources with the four call-site semantics
# --------------------------------------------------------------------------

class UniformSource:
    """Idealised uniform byte source (the 'equivalent generator' reference).
    Deterministic when seeded; each call-site method applies the site test.
    """

    def __init__(self, seed: int = 0x5EED):
        self._s = seed & 0xFFFFFFFF or 1
        self.reads = 0

    def _byte(self) -> int:
        # xorshift32 — arbitrary but deterministic; any PRNG with the same
        # per-site odds qualifies as an "equivalent generator" (G3 decision).
        x = self._s
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self._s = x & 0xFFFFFFFF
        self.reads += 1
        return x & 0xFF

    # -- call-site API (same protocol as ObservedSource / LfsrSource) ------
    def gate_byte(self) -> int:
        return self._byte()

    def type_byte(self) -> int:
        return self._byte()

    def special_byte(self) -> int:
        return self._byte()

    def sign_byte(self) -> int:
        return self._byte()

    # -- site semantics ------------------------------------------------------
    @staticmethod
    def gate_passes(byte: int) -> bool:
        """$0C12 CMP #$FC / $0C14 BCS."""
        return byte >= GATE_THRESHOLD

    @staticmethod
    def type_accepts(byte: int):
        """$0C20 AND #$07; $0C22/$0C29 reject 0 and 7. Returns type or None."""
        t = byte & 7
        return None if t in TYPE_REJECT else t

    @staticmethod
    def special_bit_set(byte: int) -> bool:
        """$0C33 BPL: bit7 set -> special attempt."""
        return bool(byte & 0x80)

    @staticmethod
    def sign_flip(byte: int) -> bool:
        """$0C8A BPL: bit7 set -> dir := $FF."""
        return bool(byte & 0x80)


class ObservedSource:
    """Replays an explicit list of bytes (one per $D20A read), in order.

    Used by the validator to drive the model with the read sequence that the
    golden traces require, and by any future live capture that records $D20A
    reads. Raises ``IndexError`` if the model reads more bytes than provided
    (which would itself be a model/trace inconsistency signal).
    """

    def __init__(self, bytes_: list[int]):
        self._bytes = list(bytes_)
        self.pos = 0

    def _take(self) -> int:
        if self.pos >= len(self._bytes):
            raise IndexError("RNG stream exhausted — model read more $D20A "
                             "values than the trace/knowledge provides")
        b = self._bytes[self.pos]
        self.pos += 1
        return b

    def gate_byte(self) -> int:
        return self._take()

    def type_byte(self) -> int:
        return self._take()

    def special_byte(self) -> int:
        return self._take()

    def sign_byte(self) -> int:
        return self._take()

    # inherit the static semantics from UniformSource
    gate_passes = staticmethod(UniformSource.gate_passes)
    type_accepts = staticmethod(UniformSource.type_accepts)
    special_bit_set = staticmethod(UniformSource.special_bit_set)
    sign_flip = staticmethod(UniformSource.sign_flip)


class LfsrSource:
    """Pokey17Lfsr wrapped in the call-site byte protocol. The cycle distance
    between reads is a free parameter (it is exactly the unknown that makes
    bit-exact reproduction impossible without cycle-exact emulation — A3)."""

    def __init__(self, state: int = 0x0ACE, cycles_between_reads: int = 0,
                 invert_reads: bool = True):
        self.lfsr = Pokey17Lfsr(state, invert_reads)
        self.cbr = cycles_between_reads

    def _byte(self) -> int:
        self.lfsr.clock(self.cbr)
        return self.lfsr.read()

    def gate_byte(self) -> int:
        return self._byte()

    def type_byte(self) -> int:
        return self._byte()

    def special_byte(self) -> int:
        return self._byte()

    def sign_byte(self) -> int:
        return self._byte()

    gate_passes = staticmethod(UniformSource.gate_passes)
    type_accepts = staticmethod(UniformSource.type_accepts)
    special_bit_set = staticmethod(UniformSource.special_bit_set)
    sign_flip = staticmethod(UniformSource.sign_flip)


def odds_table() -> str:
    """Human-readable per-site odds (for docs/atari_models.md)."""
    lines = ["site  addr    test                    odds (uniform source)"]
    for sid, addr, purpose, test, outcomes, odds in CALL_SITES:
        lines.append(f"{sid:<5} ${addr:04X}  {test:<23} {odds}")
    lines.append("")
    lines.append("spawn probability per empty-slot VBI: slots 0/2 = 3/256 (~1.17%);")
    lines.append("slot 1 = (1/64)*(1/2*3/4 + 1/2*g) with g = P(($3087&3)==0)")
    lines.append("       (g=1/4 -> 1/128, g=1 -> 1/64, g=0 -> 3/256)")
    return "\n".join(lines)


if __name__ == "__main__":
    print(odds_table())