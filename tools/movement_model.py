"""Seawolf II - object movement / row scroll / display-list model (Stage 1 step 4c).

Models the per-frame movement, scrolling and display-list state produced by the
deferred VBI (`$0965`) that the golden traces capture:

  * the per-row scroll counters `$3008-$3010` (values 0-3) and the display-list
    LMS pointers they move (the `$1277` helper),
  * the display-list copy window `$051F-$0562`: the 80-byte copy from `$2512`
    (INIT, `$0707`), the attract page-flip strip `$053A-$054B` <- `$2500`
    (`$09C6-$09D4`), the spawn/despawn row writes (`$0C91`/`$136D`) and the
    type-7 banner bytes `$054C-$054F` (`$0C5D`/`$0A16`),
  * the boat drift `$303B-$303E` (once per 256 frames, `$14 == 0`, `$11C4`),
  * the player X `$308D/$308E` (1 px/frame, clamped `$38`/`$C8`, `$0E06`) and
    the player-row scroll it drives (`$0E35`),
  * the presentation cadence `$307A`/`$307B`/`$30B0`/`$30B1` (`$0B36-$0BFD`)
    and the title/bonus message pointers `$CA-$CD` (`$0B62-$0B88`),
  * the PMG position *sources* the hardware copies (boat `$303B-$303E` ->
    HPOSP0-3 at `$0994`; shots `$302B-$302E` -> HPOSM0-3 at `$0A2C`; P1 shots
    `$302F-$3032` -> HPOSP0-3 in DLI band 4 at `$1462`),
  * the per-frame DISPLAY MODEL STATE (`display_state()`): for each of the 27
    screen rows the LMS pointer, HSCROL fine counter, CHBASE and row kind -
    what the Stage 3 renderer needs.

Rule provenance ([V-stat] disassembly address / [V-live] golden trace / [H]
hypothesis) is documented in `docs/atari_models.md`, section "Object movement
and row scrolling".  This module has no randomness and does no I/O:
`movement_validate.py` feeds it the trace's own inputs and compares the bytes.
"""
from __future__ import annotations

# ---------------------------------------------------------------- constants ---

DL_BASE = 0x051F            # SDLSTL - display-list copy window start
DL_WINDOW = 0x44            # bytes $051F..$0562 checked by the validator
DL_FULL = 0x50              # 80 bytes copied from $2512 by INIT ($0707)

# $15D4 row-offset table: offset of the LMS *low* byte inside the DL window,
# per row index Y.  $15D4..$15DC = 0A 10 16 1C 22 28 32 32 38.        [V-stat]
ROW_PTR_OFF = (0x0A, 0x10, 0x16, 0x1C, 0x22, 0x28, 0x32, 0x32, 0x38)

# Row map: (row index Y, first DL entry address, screen rows, object).
# Y indexes both the scroll counter `$3008+Y` and `$15D4+Y`.         [V-stat]
ROW_MAP = (
    (0, 0x0528, (7, 8), "target slot 0"),
    (1, 0x052E, (9, 10), "target slot 1"),
    (2, 0x0534, (11, 12), "target slot 2"),
    (3, 0x053A, (13, 14), "background wave 0"),
    (4, 0x0540, (15, 16), "background wave 1"),
    (5, 0x0546, (17, 18), "background wave 2"),
    (7, 0x0550, (21, 22), "player 0 row"),
    (8, 0x0556, (23, 24), "player 1 row"),
)

# Screen-row geometry: 27 rows x 8 lines = 216 lines.  From the stage-0
# display-list decode (assets/atari/runtime/boot/play_dlist.json) and
# docs/FEASIBILITY.md section 2.  (row, DL address, kind, HSCROL bit, LMS).
DL_ROWS = (
    (0, 0x051F, "blank", False, False),
    (1, 0x0520, "blank", False, False),
    (2, 0x0521, "blank", False, False),
    (3, 0x0522, "mode4", False, True),
    (4, 0x0525, "mode4", False, False),
    (5, 0x0526, "mode4", False, False),
    (6, 0x0527, "mode4", False, False),
    (7, 0x0528, "mode4", True, True),
    (8, 0x052B, "mode4", True, True),
    (9, 0x052E, "mode4", True, True),
    (10, 0x0531, "mode4", True, True),
    (11, 0x0534, "mode4", True, True),
    (12, 0x0537, "mode4", True, True),
    (13, 0x053A, "mode4", True, True),
    (14, 0x053D, "mode4", True, True),
    (15, 0x0540, "mode4", True, True),
    (16, 0x0543, "mode4", True, True),
    (17, 0x0546, "mode4", True, True),
    (18, 0x0549, "mode4", True, True),
    (19, 0x054C, "mode2", False, True),
    (20, 0x054F, "mode2", False, False),
    (21, 0x0550, "mode4", True, True),
    (22, 0x0553, "mode4", True, True),
    (23, 0x0556, "mode4", True, True),
    (24, 0x0559, "mode4", True, True),
    (25, 0x055C, "mode2", False, True),
    (26, 0x055F, "mode2", False, False),
)

# Screen row -> index into `$3008` of the HSCROL value that row displays.
# Set by DLI events 3..11 (see DLI_SCHEDULE); counter 6 (`$300E`) unused.
ROW_HSCROL_IDX = {7: 0, 8: 0, 9: 1, 10: 1, 11: 2, 12: 2,
                  13: 3, 14: 3, 15: 4, 16: 4, 17: 5, 18: 5,
                  21: 7, 22: 7, 23: 8, 24: 8}

# Screen row -> CHBASE in effect.  The OS VBI restores `$38` (from `$02F4`);
# the DLI chain switches to `$20` for the mode-2 text rows.           [V-stat]
ROW_CHBASE = {r: 0x38 for r in range(27)}
ROW_CHBASE.update({19: 0x20, 20: 0x20, 25: 0x20, 26: 0x20})

# DLI schedule: (event index, handler, DL entry that raises it, counter index
# written to HSCROL ($D404) or None, effect).  Reference data only - no
# computation below reads it; the validated row->counter mapping is
# ROW_HSCROL_IDX.  The handler/effect columns agree with the measured table
# tests/data/atari_raster_events.json (`events`: handler, raster line, register
# sources); the "DL entry" column is the Stage 0 decode and was not re-verified
# here, so treat it as [H] until Stage 3 confirms it against the renderer.
DLI_SCHEDULE = (
    (0, 0x13F0, 0x0521, None, "COLBK<=$1F73; VDSLST<=$140C"),
    (1, 0x140C, 0x0522, None, "COLBK<=$1F74; VDSLST<=$1428"),
    (2, 0x1428, 0x0525, None, "COLPM0-3<=$1F6A; COLBK<=$1F75; VDSLST<=$1453"),
    (3, 0x1453, 0x0526, 0,
     "HPOSP0-3<=$302F-$3032; COLPF0/1/2<=$1F6E/$1F6F/$1F70; COLBK<=$15B2"),
    (4, 0x14A7, 0x052B, 1, ""),
    (5, 0x153F, 0x0531, 2, "COLBK<=$15B3"),
    (6, 0x14A7, 0x0537, 3, ""),
    (7, 0x14A7, 0x053D, 4, ""),
    (8, 0x1573, 0x0543, 5, "COLBK/COLPF2<=$15B4"),
    (9, 0x14EB, 0x0549, 7, "CHBASE<=$20; HSCROL<=$3009[6]=$300F (player 0)"),
    (10, 0x1505, 0x054F, None, "CHBASE<=$38; COLPF2<=$1F70; COLPF1<=$15B6"),
    (11, 0x14A7, 0x0553, 8, "HSCROL<=$3008[8]=$3010 (player 1)"),
    (12, 0x1522, 0x0559, None, "CHBASE<=$20; COLPF2<=$15B5; COLPF1<=$15B7"),
)

# `$15B8`/`$15C6` dispatch tables (handler addresses), image values:
DLI_TABLE_HI = (0x14, 0x15, 0x14, 0x14, 0x15, 0x14, 0x15, 0x14,
                0x15, 0x14, 0x14, 0x14, 0x14, 0x14)
DLI_TABLE_LO = (0xA7, 0x3F, 0xA7, 0xA7, 0x73, 0xEB, 0x05, 0xA7,
                0x22, 0xA7, 0xA7, 0xA7, 0xA7, 0xA7)

# `$0278` stick-shadow bits used by `$0E08`/`$0E18`: bit2 gates "move left",
# bit3 gates "move right".  Live behaviour (docs/atari_models.md): 1 px per
# frame while a direction is held, so a held direction CLEARS its bit and the
# centred position leaves both set.
STICK_CENTRE = 0x0C
STICK_LEFT = 0x08
STICK_RIGHT = 0x04

BOAT_INIT = (0x40, 0x48, 0xC0, 0xC8)      # $303B-$303E (from $0941-$0944)
PX_INIT = (0x60, 0xA0)                    # $308D/$308E (from $06BE/$06C3)


def _new_slot() -> dict:
    return dict(occ=0, type=0, dir=0, aux=0, e4e=0, ctr=0, timer=0)


class MovementModel:
    """Per-frame movement/scroll state.  One `step()` = one deferred VBI."""

    def __init__(self, template: bytes, dl0: bytes, *,
                 boat0=BOAT_INIT, px0=PX_INIT, t307a=0, t307b=0x9F,
                 t30b0=0, t30b1=0, ptrs=(0x00, 0x00, 0x00, 0x00),
                 slots=None, shotx=None, t30a5=0):
        self.template = bytes(template[:DL_FULL])
        self.dl = bytearray((bytes(dl0) + b"\x00" * DL_WINDOW)[:DL_WINDOW])
        self.cnt = [0] * 9                   # $3008..$3010
        self.boat = list(boat0)              # $303B..$303E
        self.px = list(px0)                  # $308D,$308E
        self.shotx = list(shotx or [0] * 8)  # $302B..$3032
        self.t307a = t307a
        self.t307b = t307b
        self.t30b0 = t30b0
        self.t30b1 = t30b1
        self.ptrs = list(ptrs)               # $CA..$CD
        self.slots = [dict(s) for s in (slots or [_new_slot() for _ in range(3)])]
        self.t30a5 = t30a5
        self.frame = 0

    # ------------------------------------------------------------- helpers ---
    def _dec16(self, off: int) -> None:
        """`DEC $051F,X` / `DEC $0520,X` with the helper's borrow test."""
        lo = (self.dl[off] - 1) & 0xFF
        self.dl[off] = lo
        if lo == 0xFF:
            self.dl[off + 1] = (self.dl[off + 1] - 1) & 0xFF

    def _inc16(self, off: int) -> None:
        """`INC $051F,X` / `INC $0520,X` with the helper's carry test."""
        lo = (self.dl[off] + 1) & 0xFF
        self.dl[off] = lo
        if lo == 0:
            self.dl[off + 1] = (self.dl[off + 1] + 1) & 0xFF

    def scroll(self, y: int, x: int) -> None:
        """The `$1277` helper (`L_1277`): one row's fine-scroll step.

        `y` = row index (counter `$3008+Y`, DL offsets `$15D4+Y`), `x` =
        direction byte (`$01`, `$FF`, anything else = no-op).  The counter
        lives in 0..3; when it wraps 3->0 (x=$01) or 0->3 (x=$FF) the 16-bit
        LMS pointer pair of the row's two display-list entries moves by one
        byte (-1 for x=$01, +1 for x=$FF).
        """
        c = self.cnt[y]
        off = ROW_PTR_OFF[y]
        if x == 0xFF:
            if c != 0:
                self.cnt[y] = (c - 1) & 0xFF
            else:
                self.cnt[y] = 3
                self._inc16(off)
                self._inc16(off + 3)
        elif x == 0x01:
            if c != 3:
                self.cnt[y] = c + 1
            else:
                self.cnt[y] = 0
                self._dec16(off)
                self._dec16(off + 3)
        # else: X is neither $01 nor $FF -> the routine returns untouched

    def spawn_row(self, slot: int, direction: int) -> None:
        """Spawn DL write `$0C91-$0CBB`: the template pointers plus `$30` when
        the direction byte is positive (`BPL`), else `$00`; counter reset
        (`$0C71`)."""
        off = ROW_PTR_OFF[slot]
        delta = 0x30 if (direction & 0x80) == 0 else 0x00
        lo = self.template[off] + delta
        self.dl[off] = lo & 0xFF
        self.dl[off + 1] = (self.template[off + 1] + (lo >> 8)) & 0xFF
        lo2 = self.template[off + 3] + delta
        self.dl[off + 3] = lo2 & 0xFF
        self.dl[off + 4] = (self.template[off + 4] + (lo2 >> 8)) & 0xFF
        self.cnt[slot] = 0

    def reset_row(self, slot: int) -> None:
        """`$136D` (despawn): DL pointers back to the template, counter 0."""
        off = ROW_PTR_OFF[slot]
        for i in range(5):
            self.dl[off + i] = self.template[off + i]
        self.cnt[slot] = 0

    # ------------------------------------------------------- VBI sub-steps ---
    def movement_loop(self) -> None:
        """`$0AD7-$0B17`: target movement/despawn, slots 2 -> 0."""
        for slot in (2, 1, 0):
            s = self.slots[slot]
            if not s["occ"]:
                continue
            if s["aux"] == 0:
                s["aux"] = s["e4e"]
                self.scroll(slot, s["dir"])
                s["ctr"] = (s["ctr"] + 1) & 0xFF
                if s["ctr"] >= 0xC0:
                    s.update(occ=0, dir=0, ctr=0, type=0)
            else:
                s["aux"] = (s["aux"] - 1) & 0xFF

    def explosion_loop(self) -> None:
        """`$0DC6-$0DFB`: hit-target timers; type 8->9->10->11, then the
        `$136D` despawn (DL restore) at type 11."""
        for slot in (2, 1, 0):
            s = self.slots[slot]
            if s["type"] < 8:
                continue
            s["timer"] = (s["timer"] - 1) & 0xFF
            if s["timer"] != 0:
                continue
            s["type"] = (s["type"] + 1) & 0xFF
            if s["type"] == 0x0B:
                self.reset_row(slot)
                s.update(occ=0, type=0, dir=0, ctr=0)
            else:
                s["timer"] = 8

    def presentation(self, level: int) -> None:
        """`$0B36-$0BFD`: the presentation block (only when the cadence gate
        passed and `$04C6 == 0`)."""
        self.scroll(3, 0xFF)                 # $0B3A: background row 3 left
        self.scroll(4, 0x01)                # $0B40: background row 4 right
        self.scroll(5, 0xFF)                # $0B46: background row 5 left
        self.t307a ^= 1                      # $0B49-$0B53
        if self.t307a == 0:
            return
        self.t307b = (self.t307b - 1) & 0xFF                 # $0B58
        if self.t307b == 0x10:                               # $0B5E
            if level:
                self.ptrs = [0xC6, 0x2D, 0x16, 0x2E]         # $0B67-$0B77
            else:
                self.ptrs = [0x26, 0x2D, 0x76, 0x2D]         # $0B7A-$0B88
        if self.t307b == 0x02:                              # $0B8D-$0B93
            self.t30b1 = 1
        if self.t307b == 0xFF:                              # $0B96-$0BFD
            self.t307b = 0x4F                               # $0B9D-$0B9F
            self._dl_shuffle()
            self.t30b0 = 1                                 # $0BFB-$0BFD

    def _dl_shuffle(self) -> None:
        """`$0BA2-$0BFA`: the `$307B == $FF` title page shuffle.  Never reached
        in the goldens ([V-stat] only); implemented literally."""
        y = 3
        x = ROW_PTR_OFF[y] + 0x0C          # $15D4[3] + $0C  = $28
        while True:
            for base in (x, x + 3):        # the two 16-bit LMS pointers
                lo = self.dl[base] - 0x28
                borrow = 1 if lo < 0 else 0
                self.dl[base] = lo & 0xFF
                self.dl[base + 1] = (self.dl[base + 1] - borrow) & 0xFF
            if x == ROW_PTR_OFF[y]:
                break
            x = ROW_PTR_OFF[y]
        for base in (x + 6, x + 9):        # $0525,X / $0528,X  (+$28)
            lo = self.dl[base] + 0x28
            self.dl[base] = lo & 0xFF
            self.dl[base + 1] = (self.dl[base + 1] + (lo >> 8)) & 0xFF

    def move_players(self, player: int, sticks) -> None:
        """`$0DFD-$0E3E`: player X and the player-row scroll.

        `sticks` = [`$0278`, `$0279`].  `$04C7 == 1` runs two iterations (port
        1 then port 0); `$04C7 == 0` one (port 0).  Per iteration: move
        `$308D+Y` by -1/0/+1 inside the `$38`/`$C8` clamps, then scroll row
        `Y+7` with the same direction byte.
        """
        y = player
        while True:
            stick = sticks[y]
            x = 0
            if (stick & 0x04) == 0 and self.px[y] >= 0x38:
                x = -1
            if (stick & 0x08) == 0 and self.px[y] < 0xC8:
                x = 1
            self.px[y] = (self.px[y] + x) & 0xFF
            self.scroll(y + 7, x & 0xFF)
            y = (y - 1) & 0xFF
            if y > 0x7F:
                break

    def boat_drift(self) -> None:
        """`$11BE-$11CD`: once per 256 frames (when `$14 == 0`)."""
        self.boat[0] = (self.boat[0] + 1) & 0xFF
        self.boat[1] = (self.boat[1] + 1) & 0xFF
        self.boat[2] = (self.boat[2] - 1) & 0xFF
        self.boat[3] = (self.boat[3] - 1) & 0xFF

    def attract_pageflip(self, scr2500: bytes) -> None:
        """`$09C6-$09D4`: in attract (`$04C6 != 0`) the 18 bytes `$2500..$2511`
        are copied over the display-list bytes `$053A-$054B` every frame."""
        for i in range(0x12):
            self.dl[0x1B + i] = scr2500[i]

    def do_init(self) -> None:
        """INIT (`$0628`) effects owned by this subsystem: the DL copy from
        `$2512` (`$0707`), the block clear (`$063D`), `$307B = $9F` (`$06B9`),
        the boat/player resets."""
        self.dl = bytearray(self.template[:DL_WINDOW])
        self.cnt = [0] * 9
        self.boat = list(BOAT_INIT)
        self.px = list(PX_INIT)
        self.shotx = [0] * 8
        self.t307a = 0
        self.t307b = 0x9F
        self.t30b0 = 0
        self.t30b1 = 0
        self.slots = [_new_slot() for _ in range(3)]
        self.t30a5 = 0

    # ------------------------------------------------------------ one VBI ---
    def step(self, *, mode: int, level: int, player: int, sticks,
             events=(), t14: int = 0, t30a5: int = 0, t30a6: int = 0,
             t30a8: int = 0,
             scr2500: bytes = b"", skip_presentation: bool = False,
             mode_prev=None, vbi_early_exit: bool = False) -> dict:
        """Run one deferred VBI, in the order the code runs it.

        `events` are the externally decided target events (`spawn`, `hit`,
        `despawn_dl`, `fire`, `expire`); `t14` is the OS frame counter (`$14`);
        `t30a5` is `$30A5` before this VBI (the type-7 banner countdown);
        `scr2500` is the 18 bytes `$2500..$2511` (attract page flip);
        `skip_presentation` suppresses the cadence block on the first beat of a
        play epoch (see the validator's exclusion note);
        `t30a6`/`t30a8` are the round-phase flags: `$1130-$1154` clears the
        player-0 shot-X bytes `$302B-$302E` (and PMG `$D004-$D007`) while
        `$30A6 != 0 and $30A8 == 0` (the round-over/results phase);
        `mode_prev` is `$04C6` as of the *previous* frame - the attract page
        flip at `$09C6` reads the flag the foreground set while the previous
        frame ran, so the flip visible in frame N follows the mode of frame
        N-1, not of frame N (`[V-stat]` + `[V-live]` transition frames).
        `vbi_early_exit` marks the frames where `$D01F` bit 0 was clear: the
        handler then runs only the page flip, increments `$3001`, clears
        `$04C6` and jumps out (`$09D6-$09E5`), so no gameplay update happens.
        """
        # $09C6-$09D4: attract page flip (runs first, in attract only)
        if (mode if mode_prev is None else mode_prev) != 0:
            self.attract_pageflip(scr2500)

        if vbi_early_exit:
            # $09D6-$09E5: $D01F bit0 clear -> INC $3001, $04C6 = 0, leave
            self.frame += 1
            return self.windows()

        # $0A0C-$0A2A: the type-7 banner runs out
        if t30a5 != 0:
            self.t30a5 = (t30a5 - 1) & 0xFF
            if self.t30a5 == 0:
                self.dl[0x2D] = 0x42        # $054C
                self.dl[0x2E] = 0x96        # $054D
                self.dl[0x2F] = 0x26        # $054E
                self.dl[0x30] = 0x82        # $054F
        else:
            self.t30a5 = 0

        # $0AD7-$0B17: target movement / natural despawn
        self.movement_loop()

        # $0B19-$0BFD: cadence gate + presentation block
        if (mode == 0 and not skip_presentation
                and (t14 & (3 if level == 0 else 7)) == 0):
            self.presentation(level)

        # $0C00-$0CBE: spawn block; $0CC7-$0D76: collision marking
        for ev in events:
            kind = ev[0]
            if kind == "spawn":
                _, slot, typ, direction, e4e = ev
                s = self.slots[slot]
                s.update(occ=1, type=typ, dir=direction, aux=0, ctr=0, e4e=e4e)
                self.spawn_row(slot, direction)
                if typ == 7 and mode == 0:      # $0C3F-$0C5A
                    self.dl[0x2E] = 0xE6        # $054D
                    self.dl[0x2F] = 0x26        # $054E
                    self.dl[0x2D] = 0x44        # $054C
                    self.dl[0x30] = 0x84        # $054F
                    self.t30a5 = 0x20           # $0C44: banner countdown
            elif kind == "hit":
                self.slots[ev[1]].update(type=8, dir=0, timer=8)
            elif kind == "despawn_dl":
                self.reset_row(ev[1])

        # $0DC6-$0DFB: explosion timers (may despawn via $136D)
        self.explosion_loop()

        # $0DFD-$0E3E: player movement + player-row scroll
        if mode == 0:
            self.move_players(player, sticks)

        # $0E40-$0EAB: fire (shot X = the firing player's X, $0E8E-$0E91);
        # $0EB2-$0EE4: when a shot's life runs out its X byte is cleared too
        for ev in events:
            if ev[0] == "fire":
                _, who, slot = ev
                self.shotx[slot] = self.px[who]
            elif ev[0] == "expire":
                self.shotx[ev[1]] = 0

        # $1130-$1154: round-over phase clears the player-0 shot X bytes
        if t30a6 != 0 and t30a8 == 0:
            self.shotx[0:4] = [0, 0, 0, 0]

        # $11BE-$11CD: boat drift, once per 256 frames
        if (t14 & 0xFF) == 0:
            self.boat_drift()

        self.frame += 1
        return self.windows()

    def windows(self) -> dict:
        """Predicted post-VBI bytes of every window the validator checks."""
        return {
            "disp": bytes(self.dl),
            "cnt": bytes(self.cnt),
            "shotx": bytes(self.shotx),
            "boat": bytes(self.boat),
            "px": bytes(self.px),
            "flags": (self.t307a, self.t307b, self.t30b0, self.t30b1),
            "ptrs": bytes(self.ptrs),
        }

    # ------------------------------------------------- display model state ---
    def display_state(self) -> list:
        """Per-frame DISPLAY MODEL STATE for the Stage 3 renderer: for each of
        the 27 screen rows the LMS pointer, the HSCROL fine counter, the
        CHBASE and the row kind.  `hscrol_idx` is the index into `$3008..`
        whose value the row displays (None for rows without HSCROL)."""
        out = []
        for row, addr, kind, hscrol, lms in DL_ROWS:
            off = addr - DL_BASE
            idx = ROW_HSCROL_IDX.get(row)
            entry = {
                "row": row, "dl_addr": addr, "kind": kind,
                "hscrol_enabled": hscrol, "lms_decoded": lms,
                "hscrol_idx": idx,
                "chbase": ROW_CHBASE[row],
                "lms_ptr": None, "hscrol": None,
            }
            if idx is not None and off + 2 < len(self.dl):
                entry["lms_ptr"] = self.dl[off + 1] | (self.dl[off + 2] << 8)
                entry["hscrol"] = self.cnt[idx]
            out.append(entry)
        return out