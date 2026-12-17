"""Seawolf II — SOUND STATE model (Stage 1 step 4e).

The game's sound *state* as visible from the golden traces — the stable RAM
copies, not the POKEY registers themselves:

  * ``$3084``  shot SFX counter        (set ``$1F`` at ``$0E9B`` on fire)
  * ``$3085``  explosion SFX counter   (set ``$20`` at ``$0D75`` on hit/record)
  * ``$30B2``  title-music step        (INC ``$0872``; the ``$086A`` player)
  * ``$3012``  console-hold scratch    (written ``$09FD``; never read)

and the POKEY register-write schedule the disassembly computes per frame
(``$D200-$D20F``), which the model reproduces byte-exactly from the image
constants — the *schedule*, i.e. what the game would write, not a live
capture (the full POKEY inventory is step 6).

POKEY register map [V-stat + Mapping the Atari POKEY chapter]:

  $D200 AUDF1  $D201 AUDC1   channel 1: AUDF = frequency divider,
  $D202 AUDF2  $D203 AUDC2   AUDC  = distortion + volume control (the
  $D204 AUDF3  $D205 AUDC3   control registers hold the volume/distortion
  $D206 AUDF4  $D207 AUDC4   bytes; the INIT mute writes ``0`` to the four
  $D208 AUDCTL AUDC registers — ``$062D-$0639``)
  $D20F (IRQ status/clear, written ``$03`` at ``$0760``)

Every game write below matches that map: the pitch tables go to the even
(AUDF) addresses, the ``$A6/$A4`` control bytes and the volume envelopes to
the odd (AUDC) addresses.

Channels as mapped by this game [V-stat]:

  ch1 (AUDC1/AUDF1)  shot SFX       — counter ``$3084``, volume 8 -> 0
                                     (tables ``$1EC2``/``$1EA2``, ``$0EEF-$0F01``)
  ch2 (AUDC2/AUDF2)  explosion SFX — counter ``$3085``, volume 15 -> 0
                                     (tables ``$1EE2``/``$1F02``, ``$0F04-$0F16``)
  ch3 (AUDC3/AUDF3)  periodic noise while a target of type 5/6 is present
                                     (``$0F1E-$0F47``)
  ch4 (AUDC4/AUDF4)  pure tone while the special slot-1 target (type 7) is
                                     present (``$0F4A-$0F6D``)
  title (all 4)      four pure-tone voices from the 32-entry tables
                                     ``$08C1/$08E1/$0901/$0921`` with control
                                     bytes ``$A6/$A4/$A4`` and a per-step
                                     volume on ch4 (``$30B2 & 7`` EOR ``$A7``),
                                     128 active / 128 silent steps (``$086A-$08C0``)

Nothing here reads POKEY RANDOM ($D20A); the whole image's four call sites
are the spawn path (4a). The ``frame14`` input is the OS frame counter ``$14``
(the SFX block at ``$0EE9`` and the ch3/ch4 tables index it); its value is a
per-frame event input, not modelled (external writer, 4a §3).

``tables_from_image()`` re-reads every table this model hardcodes from the
extracted ``$0400-$3BFF`` image and is called by the validator every run.
"""

from __future__ import annotations

# ---------------------------------------------------------------- rules ----

SFX_SHOT = 0x1F              # $0E99 LDA #$1F  / $0E9B STA $3084
SFX_BOOM = 0x20              # $0D73 LDA #$20  / $0D75 STA $3085

# ---- in-play SFX envelopes (each 32 bytes, indexed by the *PRE-decrement*
# ---- counter value: $0EEF loads A before DEC, TAX copies A; the live POKEY
# ---- captures confirm it: first shot pre=$1F -> AUDC1=$08/AUDF1=$00, first
# ---- boom pre=$20 -> the contiguous-table edge indexes 32.  $3084 counts
# ---- $1F->00, $3085 counts $20->00.)
SHOT_FREQ = (                 # $1EA2..$1EA1F -> $D200 (AUDF1), $0EFE-$0F01
    0x06, 0x06, 0x06, 0x06, 0x06, 0x06, 0x06, 0x06, 0x05, 0x05, 0x05, 0x05,
    0x05, 0x05, 0x05, 0x05, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04,
    0x03, 0x03, 0x02, 0x02, 0x01, 0x01, 0x00, 0x00,
)
SHOT_CTRL = (                 # $1EC2..$1EC1F -> $D201 (AUDC1), $0EF8-$0EFB
    0x00, 0x00, 0x01, 0x01, 0x02, 0x02, 0x02, 0x03, 0x03, 0x03, 0x04, 0x04,
    0x04, 0x05, 0x05, 0x05, 0x06, 0x06, 0x06, 0x07, 0x07, 0x07, 0x08, 0x08,
    0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08,
)                              # -> shot-noise volume 8 -> 0 (the "8 -> 0" pair)
BOOM_CTRL = (                 # $1EE2..$1EF1F -> $D203 (AUDC2), $0F13-$0F16
    0x00, 0x00, 0x01, 0x01, 0x01, 0x01, 0x01, 0x02, 0x02, 0x02, 0x02, 0x03,
    0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0C, 0x0C, 0x0D,
    0x0D, 0x0D, 0x0E, 0x0E, 0x0E, 0x0F, 0x0F, 0x0F,
)                              # -> explosion volume 15 -> 0 (the "15 -> 0" pair)
BOOM_FREQ = (                 # $1F02..$1F21 -> $D202 (AUDF2), $0F0D-$0F10
    0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4B,
    0x4C, 0x4D, 0x4E, 0x4F, 0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56, 0x57,
    0x58, 0x59, 0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F,
)

# ---- periodic / tone tables -----------------------------------------------
PERIODIC3 = (                 # $1F22..$1F31 -> $D205 (AUDC3), $0F37-$0F3F
    0x22, 0x22, 0x23, 0x24, 0x25, 0x24, 0x23, 0x22,  # indexed by $14 & $0F
    0x22, 0x22, 0x23, 0x24, 0x25, 0x24, 0x23, 0x22,
)
PERIODIC4 = (                 # $1F32..$1F41 -> $D207 (AUDC4), $0F5B-$0F65
    0xA6, 0xA6, 0xA5, 0xA5, 0xA4, 0xA4, 0xA3, 0xA3,  # indexed by ($14 >> 2) & $0F
    0xA2, 0xA2, 0xA2, 0xA2, 0xA1, 0xA1, 0xA1, 0xA1,
)
CH3_FREQ = 0x2C               # $0F32 LDA #$2C / $0F34 STA $D204 (while type 5/6)
CH4_FREQ = 0x60               # $0F56 LDA #$60 / $0F58 STA $D206 (while type 7)

# ---- title-music tables (32 entries each; indexed by $30B2 >> 2) -----------
MUSIC_P1 = (                  # $08C1..$08E0 -> $D200 (AUDF1), $088E-$0891
    0x6C, 0x6C, 0x6C, 0x6C, 0x55, 0x55, 0x48, 0x48, 0x40, 0x40, 0x40, 0x55,
    0x40, 0x40, 0x40, 0x40, 0x35, 0x35, 0x35, 0x35, 0x2F, 0x2F, 0x48, 0x48,
    0x35, 0x35, 0x35, 0x35, 0x35, 0x35, 0x35, 0x35,
)
MUSIC_P2 = (                  # $08E1..$0900 -> $D202 (AUDF2), $0894-$0897
    0x90, 0x90, 0x90, 0x90, 0x6C, 0x6C, 0x55, 0x55, 0x55, 0x55, 0x55, 0x6C,
    0x55, 0x55, 0x55, 0x55, 0x48, 0x48, 0x48, 0x48, 0x39, 0x39, 0x51, 0x51,
    0x48, 0x48, 0x48, 0x48, 0x48, 0x48, 0x48, 0x48,
)
MUSIC_P3 = (                  # $0901..$0920 -> $D204 (AUDF3), $089A-$089D
    0xAD, 0xAD, 0xAD, 0xAD, 0x90, 0x90, 0x6C, 0x6C, 0x6C, 0x6C, 0x6C, 0x80,
    0x6C, 0x6C, 0x6C, 0x6C, 0x55, 0x55, 0x55, 0x55, 0x48, 0x48, 0x72, 0x72,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55,
)
MUSIC_P4 = (                  # $0921..$0940 -> $D206 (AUDF4), $08A0-$08A3
    0xD9, 0xD9, 0x90, 0x90, 0xD9, 0xD9, 0x90, 0x90, 0xFF, 0xFF, 0xAD, 0xAD,
    0xFF, 0xFF, 0xAD, 0xAD, 0xD9, 0xD9, 0xAD, 0xAD, 0xC1, 0xC1, 0x90, 0x90,
    0xD9, 0xD9, 0x90, 0x90, 0xD9, 0xD9, 0xD9, 0xD9,
)
MUSIC_C1 = 0xA6               # $08A6 LDA #$A6 / $08A8 STA $D201 (AUDC1)
MUSIC_C23 = 0xA4              # $08AB LDA #$A4 / $08AD-$08B0 STA $D203/$D205
MUSIC_VOL_EOR = 0xA7          # $08B3-$08BD: ($30B2 & $07) EOR #$A7 -> $D207
MUSIC_SILENT_MIN = 0x80       # $0872 INC $30B2 / $0875 BPL: >= $80 = silent block

# ---- POKEY write lists ------------------------------------------------------
# INIT_SHARED POKEY mute ($062A-$0639 + the $0760 status write)
INIT_POKEY_WRITES = (
    (0x0D208, 0x00, "AUDCTL: 0 = clears 17-bit poly select (4a §7)"),
    (0x0D201, 0x00, "AUDC1 mute"),
    (0x0D203, 0x00, "AUDC2 mute"),
    (0x0D205, 0x00, "AUDC3 mute"),
    (0x0D207, 0x00, "AUDC4 mute"),
    (0x0D20F, 0x03, "POKEY status/IRQ write ($0760; symbols doc lists it as IRQEN)"),
)
# console-hold VBI exit ($09E8-$09FD): mute all four controls + clear $3012
HOLD_POKEY_WRITES = (
    (0x0D201, 0x00, "AUDC1 mute"),
    (0x0D203, 0x00, "AUDC2 mute"),
    (0x0D205, 0x00, "AUDC3 mute"),
    (0x0D207, 0x00, "AUDC4 mute"),
)


def tables_from_image(path: str = "assets/atari/extracted/mem_0400_3BFF.bin"):
    """Self-check: re-read every table this model hardcodes from the
    extracted $0400-$3BFF image (same pattern as the other models)."""
    import os
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        img = fh.read()

    def rd(addr, n):
        off = addr - 0x400
        return tuple(img[off:off + n])

    checks = (
        (rd(0x1EA2, 32), SHOT_FREQ),
        (rd(0x1EC2, 32), SHOT_CTRL),
        (rd(0x1EE2, 32), BOOM_CTRL),
        (rd(0x1F02, 32), BOOM_FREQ),
        (rd(0x1F22, 16), PERIODIC3),
        (rd(0x1F32, 16), PERIODIC4),
        (rd(0x08C1, 32), MUSIC_P1),
        (rd(0x08E1, 32), MUSIC_P2),
        (rd(0x0901, 32), MUSIC_P3),
        (rd(0x0921, 32), MUSIC_P4),
    )
    return all(a == b for a, b in checks)


def music_writes(step: int):
    """The POKEY write list the title-music player performs for one step.

    Pure function of ``step`` (= the value just written to ``$30B2``):
    steps ``0..7F`` play the four voices (``$0888`` block); steps ``80..FF``
    mute the four control registers (``$0877`` block).
    """
    if step >= MUSIC_SILENT_MIN:
        return [
            (0x0D201, 0x00, "AUDC1 mute"),
            (0x0D203, 0x00, "AUDC2 mute"),
            (0x0D205, 0x00, "AUDC3 mute"),
            (0x0D207, 0x00, "AUDC4 mute"),
        ]
    idx = step >> 2                       # 0..31 in the active half
    return [
        (0x0D200, MUSIC_P1[idx], "AUDF1 pitch table $08C1"),   # $088E-$0891
        (0x0D202, MUSIC_P2[idx], "AUDF2 pitch table $08E1"),   # $0894-$0897
        (0x0D204, MUSIC_P3[idx], "AUDF3 pitch table $0901"),   # $089A-$089D
        (0x0D206, MUSIC_P4[idx], "AUDF4 pitch table $0921"),   # $08A0-$08A3
        (0x0D201, MUSIC_C1, "AUDC1 = $A6"),                    # $08A8
        (0x0D203, MUSIC_C23, "AUDC2 = $A4"),                   # $08AD
        (0x0D205, MUSIC_C23, "AUDC3 = $A4"),                   # $08B0
        (0x0D207, (step & 0x07) ^ MUSIC_VOL_EOR, "AUDC4 vol cycle"),  # $08B3-$08BD
    ]


class SoundModel:
    """Per-frame sound-state machine: ``$3084/$3085/$30B2/$3012`` + the
    POKEY write schedule each frame would compute.

    The validator drives one ``vbi()`` call per frame and the fragment
    helpers at their real code positions:

      * the fire/scan hit sets the counters (``$0E9B`` / ``$0D75``), the
        ``$0EE9`` SFX block decrements them on odd-``$14`` frames and writes
        the envelopes, and the ``$0F1E``/``$0F4A`` blocks write ch3/ch4
        every play-mode VBI — all inside ``vbi()``;
      * the foreground attract clear (``$079F/$07A2``) = ``clear_sfx()``;
      * the music player (``$086A``) = ``step_music()``;
      * the console-hold VBI exit (``$09E8``) = ``console_hold_exit()``;
      * INIT_SHARED = ``reset()`` + ``init_pokey_writes``.
    """

    def __init__(self, blk: bytes | None = None):
        self.sfx_shot = 0        # $3084
        self.sfx_boom = 0        # $3085
        self.music = 0           # $30B2
        self.scratch_3012 = 0    # $3012 (written only by the hold path/INIT)
        if blk is not None:
            self.load(blk)

    def load(self, blk: bytes):
        """Seed from a golden frame (frame-0 convention, 4a-4d)."""
        self.sfx_shot = blk[0x84]
        self.sfx_boom = blk[0x85]
        self.music = blk[0xB2]
        self.scratch_3012 = blk[0x12]

    def reset(self):
        """INIT_SHARED semantics for this subsystem: ``$3084/$3085/$30B2``
        and ``$3012`` are inside the ``$3000-$30FF`` block clear
        ($063D-$0650); POKEY is muted by ``init_pokey_writes()``."""
        self.sfx_shot = 0
        self.sfx_boom = 0
        self.music = 0
        self.scratch_3012 = 0

    @staticmethod
    def init_pokey_writes():
        """The POKEY writes INIT_SHARED performs ($062A-$0639 + $0760)."""
        return list(INIT_POKEY_WRITES)

    # ------------------------------------------------------------- VBI
    def vbi(self, *, mode_prev: int, fired: bool = False, boom: bool = False,
            parity_odd: bool = False, target_types=(0, 0, 0),
            frame14: int = 0):
        """One deferred-VBI pass ($0965 body), in code order:

          scan hit (``$0D75``) sets ``$3085``      -> ``boom=True``
          fire (``$0E9B``) sets ``$3084``          -> ``fired=True``
          SFX block (``$0EE9-$0F18``): counter-- + envelope writes (``$14``&1)
          ch3 block (``$0F1E-$0F47``): type 5/6 present (``$04C6==0`` only)
          ch4 block (``$0F4A-$0F6D``): slot-1 type 7 (``$04C6==0`` only)

        ``mode_prev`` = ``$04C6`` as the VBI sees it this frame (the value
        before any same-VBI rewrite, e.g. the ``$1128`` return-to-attract);
        ``target_types`` = the post-VBI ``$3048/$3049/$304A`` bytes (the
        sound block runs late in the VBI, after every type write).
        Returns the POKEY write list ``[(addr, value), ...]`` — plus the
        ``$3084/$3085`` fields are the state.
        """
        writes = []
        if boom:
            self.sfx_boom = SFX_BOOM               # $0D75
        if fired:
            self.sfx_shot = SFX_SHOT              # $0E9B
        if parity_odd:                            # $0EE9-$0EF1
            if self.sfx_shot:                     # $0EEF/$0EF2
                pre = self.sfx_shot               # A loaded BEFORE DEC ($0EEF)
                self.sfx_shot -= 1                # $0EF4 DEC
                # TAX copies A (the pre-decrement counter): tables index pre.
                writes.append((0x0D201, SHOT_CTRL[pre],
                               "AUDC1 shot volume (8->0)"))          # $0EFB
                writes.append((0x0D200, SHOT_FREQ[pre],
                               "AUDF1 shot freq"))                   # $0F01
            if self.sfx_boom:                     # $0F04/$0F07
                pre = self.sfx_boom               # pre-decrement index
                self.sfx_boom -= 1                # $0F09 DEC
                if pre >= 32:
                    # index-32 edge: $1F02[32]=$1F22[0]=$22,
                    # $1EE2[32]=$1F02[0]=$40 (volume 0); contiguous tables.
                    writes.append((0x0D202, 0x22,
                                   "AUDF2 explosion freq (idx-32 edge)"))   # $0F10
                    writes.append((0x0D203, 0x40,
                                   "AUDC2 explosion volume (idx-32 edge, vol 0)"))  # $0F16
                else:
                    writes.append((0x0D202, BOOM_FREQ[pre],
                                   "AUDF2 explosion freq"))              # $0F10
                    writes.append((0x0D203, BOOM_CTRL[pre],
                                   "AUDC2 explosion volume (15->0)"))    # $0F16
        if mode_prev == 0:                       # $0F1C/$0F2B: ch3 (type 5/6)
            if any(t in (5, 6) for t in target_types):
                writes.append((0x0D204, CH3_FREQ, "AUDF3 periodic freq"))
                writes.append((0x0D205, PERIODIC3[frame14 & 0x0F],
                               "AUDC3 periodic ctrl"))
            else:
                writes.append((0x0D205, 0x00, "AUDC3 off"))
        if mode_prev == 0:                       # $0F4D: ch4 (slot-1 type 7)
            if target_types[1] == 7:
                writes.append((0x0D206, CH4_FREQ, "AUDF4 tone freq"))
                writes.append((0x0D207, PERIODIC4[(frame14 >> 2) & 0x0F],
                               "AUDC4 tone ctrl"))
            else:
                writes.append((0x0D207, 0x00, "AUDC4 off"))
        return writes

    # ---------------------------------------------------- foreground
    def clear_sfx(self):
        """Attract foreground clear, ``$079F``/``$07A2`` (mode 1 only)."""
        self.sfx_shot = 0
        self.sfx_boom = 0

    def step_music(self):
        """``JSR $086A`` — one title-music step; returns the POKEY writes
        for the new ``$30B2`` value (music-phase rules are the driver's)."""
        self.music = (self.music + 1) & 0xFF    # $0872 INC $30B2
        return music_writes(self.music)

    # ------------------------------------------------- exit / hold paths
    def console_hold_exit(self):
        """``$09E8``-``$09FD`` console-hold VBI exit: mute all four
        controls and clear ``$3012``."""
        self.scratch_3012 = 0
        return list(HOLD_POKEY_WRITES)