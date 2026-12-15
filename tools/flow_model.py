"""Seawolf II — round/mode/timer/flow state machine (Stage 1 step 4, sub-task d).

Models the per-frame game/round state that sub-tasks 4a-4c treat as external:

  * the mode flag ``$04C6`` (1 = attract/title, 0 = play) and every write site
    ($0602 INIT_ATTRACT, $0619 INIT_GAME, $0864 foreground START, $09E2 VBI
    START press, $1121 bonus continuation, $1128 expiry return);
  * the INIT chain: INIT_ATTRACT ($0600), INIT_GAME ($0612) and the shared
    INIT_SHARED ($0628) — what each clear sets ($3000-$30FF block, scores
    $04C0-$04C5, $3087=$99, $30A8/$30A9=$01, $26BE-$26E5 message rows,
    $308D/$308E, $04CB=$0F, timeout $04CC/$04CD);
  * the timer block ($1022-$1041): ``$3088`` 0-59 divider, BCD decrement of
    ``$3087``, ``INC $3089`` per elapsed second, all gated on mode 0;
  * the round-end evaluation at expiry ($104D-$112B): best-score copy
    (X=1 then X=0, whole-triple lexicographic compare), ``INC $30A6``,
    threshold re-arm BCD(5 + 45*$30A6), per-player qualification flags
    ``$30A8/$30A9``, and the branch: bonus -> "NEXT BONUS TIME AT " message +
    digits + $3087=$30 + mode stays 0 + timeout zeroed; no bonus -> $04C6=1,
    timeout re-armed $8F00;
  * the foreground console/timeout loop ($0788-$0869): START consumption
    ($3001), SELECT/OPTION toggles with the release-wait, and the attract
    timeout window check ($07A8-$07B7: high byte $04CD in $01-$7F -> zero +
    JMP ($000A) -> INIT_ATTRACT);
  * the title-page state: rank row $2EB8-$2EBF (rendered every full VBI from
    $04CE via table $1204), HIGH SCORE row $2ED6-$2EDD (rendered every full
    VBI from $04CA/$04C9/$04C8 via $1358) and the message pointers $CA-$CD
    (set by the $307B==0x10 presentation event — the cadence is owned by 4c
    and injected by the validator, the value follows $04CE);
  * the attract timeout counter $04CC/$04CD (VBI decrement $099D-$09AD with
    the low-byte-first borrow rule, init $8F00, re-arm $8F00 at round end).

Ordering facts reproduced here (all [V-stat] from docs/atari_disasm_0400.txt,
confirmed [V-live] by tools/flow_validate.py against the 11 goldens):

  * VBI order relevant to this model: timeout countdown ($099D, runs even on
    frames whose VBI exits early) -> collision-latch copy -> attract page
    flip -> START check ($09D6: $D01F bit0 clear -> INC $3001, $04C6=0,
    exit) -> console-latch check ($09E8: $02FC==$0A -> exit) -> ... gameplay
    ... -> HUD block ($0FA6-$1021: score rows, TIME, HIGH SCORE row, rank
    row) -> timer block ($1022) -> expiry/round-end ($1044-$112B) -> results
    block ($112C-$1180; no bytes in the compared windows).
  * The HUD block runs BEFORE the timer/round-end block, so the HIGH SCORE
    row sampled on frame F shows the best score as of the END of frame F-1
    (the one-frame lag measured in bonus_two_player_highscore: best changes
    at f5971, the row follows at f5972).
  * A console-key hold parks the foreground in the $02FC=$0A release-wait
    loop; every VBI of the hold exits at $09E8 — HUD/timer/round-end do not
    run (this is what produces the 21-frame rank-row lag in title_option and
    the "stalled" frames 4c reported).  The timeout countdown still runs.
  * Foreground effects are visible in the NEXT frame's sample
    (start_during_play f0: the VBI set $04C6=0 but the INIT clear is not yet
    in the sample).

Sampling convention of the goldens: sample(F) = state after VBI(F) and after
foreground(F-1).  ``FlowModel.step()`` follows exactly that: it first applies
the foreground actions queued by the previous frame, then runs the VBI part,
emits the sample, and finally queues this frame's foreground actions.

Out of scope (other subsystems, stated not hidden): shot lifecycle/collision/
score adds arrive as injected events (4b); target spawn/movement (4a);
scrolls/DL (4c); sound ($3084/$3085/$30B2); the $05B2-$05C6 HUD label buffer
and the $0580 text buffer (display side, outside the compared windows); the
results-block shot-X clears $302B-$3032/$D000-$D007 (4b/4c windows).
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# tables (re-read from the image by the validator as a self-check)
# --------------------------------------------------------------------------

SCORE_TABLE = (0x00, 0x01, 0x01, 0x03, 0x03, 0x05, 0x05, 0x10)  # $11D5, idx=type
RANK_TABLE  = b"ADMIRAL ENSIGN  !!!!"                            # $1204
BONUS_MSG   = b"NEXT BONUS TIME AT "                             # $11F1 (19 ch)

TIMER_INIT   = 0x99     # $3087 armed by INIT_SHARED $076A
TIMER_DIV    = 0x3C     # $3088 wrap value ($102D CMP #$3C)
BONUS_STEP   = 0x45     # threshold bonus step ($10A0/$10F9 ADC #$45)
THRESH_BASE  = 0x05     # $30AE base ($1092 LDA #$05)
TIMEOUT_INIT = 0x8F00   # $04CC/$04CD init ($0607-$060C) and re-arm ($10CF)

INIT_PX0 = 0x60         # $308D init ($06BC)
INIT_PX1 = 0xA0         # $308E init ($06C3)

_RANK_SBC   = 0x20      # rank chars stored as chr-$20 ($1019 SBC #$20)
_MSG_SBC    = 0x20      # message chars likewise ($10EC SBC #$20)
_DIGIT_BASE = 0x10      # BCD digit screen codes = nibble | $10 ($1266/$1270,
                        # $135D/$1366); the $1343 HUD variant ORAs $90 instead


def add_bcd(a: int, v: int) -> tuple[int, int]:
    """6502 SED-mode byte add of two valid BCD bytes (nibbles 0-9).

    Returns (result_byte, carry).  Decimal addition with a carry when the
    sum exceeds 99 — the same truth table as the SED/SBC pair at
    $1036-$103D and the ADC pair at $10A0-$10AA.
    """
    for x in (a, v):
        if (x >> 4) > 9 or (x & 0xF) > 9:
            raise ValueError(f"add_bcd: not a BCD byte: {x:#04x}")
    da = (a >> 4) * 10 + (a & 0xF)
    dv = (v >> 4) * 10 + (v & 0xF)
    s = da + dv
    carry = 1 if s >= 100 else 0
    if carry:
        s -= 100
    return ((s // 10) << 4) | (s % 10), carry


def dec_bcd1(a: int) -> int:
    """BCD decrement by 1 ($1036-$103D: SED/SEC/SBC #$1/CLD on $3087)."""
    lo = a & 0xF
    hi = a >> 4
    if lo == 0:
        lo = 9
        hi = (hi - 1) & 0xF
    else:
        lo -= 1
    return (hi << 4) | lo


def tables_from_image(path: str = "assets/atari/extracted/mem_0400_3BFF.bin"):
    """Re-read $11D5/$1204/$11F1 from the extracted image and assert they
    match the hardcoded values (self-check; run by flow_validate.py)."""
    import os
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        img = fh.read()

    def rd(addr, n):
        off = addr - 0x400
        return tuple(img[off:off + n])

    if rd(0x11D5, 8) != SCORE_TABLE:
        return False
    if bytes(rd(0x1204, 20)) != RANK_TABLE:
        return False
    if bytes(rd(0x11F1, 19)) != BONUS_MSG:
        return False
    return True


# --------------------------------------------------------------------------
# the model
# --------------------------------------------------------------------------

class FlowModel:
    """Round/mode/timer flow state machine.  One ``step()`` = one frame
    (one deferred-VBI invocation plus the foreground actions it schedules).

    Input contract (per frame, from the validator):
      ``vbi_full``    the VBI ran past the $09E8 console-latch exit (full
                      simulation frame).  False = console-hold exit OR the
                      START-press exit ($09D6-$09E5); the timeout countdown
                      runs on every frame either way.
      ``start_seen``  the VBI read $D01F bit0 clear this frame ($09D6): the
                      handler did INC $3001 / $04C6=0 / exit.
      ``hits``        iterable of (shot_slot, target_type_before_hit) — the
                      collision subsystem (4b) events; the model applies the
                      BCD score add of 4b §6 (SCORE_TABLE[type]).
      ``console_edge`` None / "select" / "option" — the foreground saw the
                      key newly down at THIS frame (the toggle lands in the
                      next sample; from the next VBI on the frame is in the
                      hold-exit — the validator calibrates this at
                      press_start+1, which makes the toggle visible at
                      press_start+2 and the hold-exit start there too).
      ``ptr_set``     True when the $307B==0x10 presentation event fires this
                      frame (cadence owned by 4c; the validator injects the
                      frame, the model derives the value from $04CE).

    Two calibration inputs the goldens pin and the disassembly cannot:
      ``timer_first_inc`` — the frame number of the first $3088 increment
                      after an INIT re-arm (boot-phase dependent; the ±1
                      first-boot jitter class of docs/atari_traces.md §6/§8.1).
      ``fg_check_phase``  — the phase of the 3-frame attract foreground
                      check cadence (the $086A music wait burns two $14
                      ticks per attract iteration).
    """

    def __init__(self, seed: dict):
        # seed carries the frame-0 golden image (the models initialise from
        # the trace's frame-0 state, as 4a/4b/4c do).
        self.mode = seed["mode"]                  # $04C6
        self.player_sel = seed["player"]          # $04C7
        self.level = seed["level"]               # $04CE
        self.scores = list(seed["scores"])        # $04C0-$04C5 (6)
        self.best = list(seed["best"])            # $04C8-$04CA (3)
        self.tout = seed["tout"]                  # $04CC/$04CD as 16-bit
        self.cb = seed.get("cb", 0x0F)            # $04CB
        self.cf = seed.get("cf", 0x00)            # $04CF (never written)
        self.t3087 = seed["t3087"]
        self.t3088 = seed["t3088"]
        self.t3089 = seed["t3089"]
        self.t30a6 = seed["t30a6"]
        self.qual = list(seed["qual"])            # $30A8/$30A9
        self.thr = list(seed["thr"])              # $30AE/$30AF
        self.px = list(seed.get("px", [INIT_PX0, INIT_PX1]))  # $308D/$308E
        self.msg = bytearray(seed["msg"])         # $26C6-$26DF (26)
        self.rank = bytearray(seed["rank"])       # $2EB8-$2EBF (8)
        self.title = bytearray(seed["title"])     # $2ED6-$2EDD (8)
        self.ptrs = list(seed["ptrs"])            # $CA-$CD
        # scheduling / calibration
        self._queue: list[tuple] = []
        self.timer_first_inc: int | None = None
        self.fg_check_phase: int = 0
        self.frame = 0
        # diagnostics
        self.events: list[str] = []

    # ------------------------------------------------------------- helpers --
    def render_rank(self) -> bytes:
        """$1009-$1021: X = $04CE*8+7 down to $04CE*8, chr-$20 -> $2EB8+Y."""
        base = (self.level & 1) * 8
        return bytes(RANK_TABLE[base + i] - _RANK_SBC for i in range(8))

    def render_title(self) -> bytes:
        """$0FF5-$1006 + $1358: best CA, C9, C8 as six screen-code digits."""
        out = bytearray()
        for b in (self.best[2], self.best[1], self.best[0]):   # CA, C9, C8
            out.append((b >> 4) | _DIGIT_BASE)
            out.append((b & 0x0F) | _DIGIT_BASE)
        return bytes(out)

    def _countdown(self) -> None:
        """$099D-$09AD: 16-bit decrement while nonzero; the low byte
        decrements alone when nonzero, otherwise the high byte and the low
        byte (which wraps $00->$FF) decrement together."""
        lo, hi = self.tout & 0xFF, (self.tout >> 8) & 0xFF
        if lo == 0 and hi == 0:
            return
        if lo != 0:
            lo = (lo - 1) & 0xFF
        else:
            hi = (hi - 1) & 0xFF
            lo = 0xFF
        self.tout = (hi << 8) | lo

    def _add_score(self, slot: int, ttype: int) -> None:
        """4b §6: BCD SCORE_TABLE[type] add into $04C2+(slot>>2) with the
        carry into $04C0+(slot>>2)."""
        if not 0 <= ttype < len(SCORE_TABLE):
            raise ValueError(f"score add: target type {ttype} out of range")
        value = SCORE_TABLE[ttype]
        lo_i = 2 + (slot >> 2)
        hi_i = 0 + (slot >> 2)
        res, carry = add_bcd(self.scores[lo_i], value)
        self.scores[lo_i] = res
        if carry:
            self.scores[hi_i], _ = add_bcd(self.scores[hi_i], 1)

    # ------------------------------------------------------------- INIT ----
    def _init_shared(self) -> None:
        """INIT_SHARED ($0628) effects inside the compared windows."""
        # $3000-$30FF block clear ($063D-$0650) — the flow bytes of blk:
        self.t3087 = self.t3088 = self.t3089 = 0
        self.t30a6 = 0
        self.thr = [0, 0]
        # $04CB = $0F ($0667)
        self.cb = 0x0F
        # $30A8/$30A9 = $01 ($066C-$066F)
        self.qual = [1, 1]
        # message rows $26BE-$26E5 cleared ($0672-$067A) -> window all zero
        self.msg = bytearray(26)
        # $308D/$308E = $60/$A0 ($06BC/$06C3)
        self.px = [INIT_PX0, INIT_PX1]
        # $3087 = $99 ($076A)
        self.t3087 = TIMER_INIT
        # ($3001 cleared at $077E and $3000 incremented at $0779 — outside
        # the compared windows; the model keeps no copy.)

    def init_attract(self) -> None:
        """INIT_ATTRACT ($0600): $04C6=1, timeout $00/$8F, then INIT_SHARED."""
        self.mode = 1
        self.tout = TIMEOUT_INIT
        self._init_shared()
        self.events.append(f"f{self.frame}: INIT_ATTRACT")

    def init_game(self) -> None:
        """INIT_GAME ($0612): $3000=0, $04C6=0, scores+timeout cleared, then
        INIT_SHARED (fall-through)."""
        self.mode = 0
        self.scores = [0] * 6
        self.tout = 0
        self._init_shared()
        self.events.append(f"f{self.frame}: INIT_GAME")

    # --------------------------------------------------------------- step ---
    def step(self, *, vbi_full: bool, start_seen: bool,
             hits=(), console_edge=None, ptr_set: bool = False) -> dict:
        f = self.frame

        # 1) foreground actions queued by the previous frame become visible.
        for op in self._queue:
            if op[0] == "toggle":
                if op[1] == "select":
                    self.player_sel ^= 1
                    self.events.append(f"f{f}: toggle select -> {self.player_sel}")
                else:
                    self.level ^= 1
                    self.events.append(f"f{f}: toggle option -> {self.level}")
            elif op[0] == "init_game":
                self.init_game()
            elif op[0] == "init_attract":
                self.init_attract()
        self._queue = []

        # 2) the VBI.
        self._countdown()                    # $099D — runs on every frame
        trunc_by_start = False
        if start_seen:
            # $09D6-$09E5: INC $3001 (not in a compared window), $04C6=0,
            # jump out — no HUD, no timer, no round-end this frame.
            self.mode = 0
            trunc_by_start = True
        if not trunc_by_start and vbi_full:
            # --- collision/score events (the scan runs mid-VBI; its exact
            # position cannot change any compared byte — scores are first
            # read by the NEXT frame's round-end/HUD).
            for slot, ttype in hits:
                self._add_score(slot, ttype)
            # --- HUD block ($0FA6-$1021), BEFORE the timer block:
            self.rank = self.render_rank()                # $1009-$1021
            self.title[0:6] = self.render_title()         # $0FF5-$1006
            # --- timer block ($1022-$1041):
            if self.mode == 0:
                if self.timer_first_inc is None or f >= self.timer_first_inc:
                    self.t3088 = (self.t3088 + 1) & 0xFF
                    if self.t3088 == TIMER_DIV:
                        self.t3088 = 0
                        self.t3087 = dec_bcd1(self.t3087)
                        self.t3089 = (self.t3089 + 1) & 0xFF
            # --- expiry / round-end ($1044-$112B):
            if self.mode == 0 and self.t3087 == 0:
                self._round_end()
            if ptr_set:
                # $0B62-$0B88 via the $307B==0x10 presentation event; the
                # cadence is 4c's, the value follows $04CE.
                self.ptrs = ([0xC6, 0x2D, 0x16, 0x2E] if self.level
                             else [0x26, 0x2D, 0x76, 0x2D])
                self.events.append(
                    f"f{f}: ptr_set -> {' '.join(f'{p:02X}' for p in self.ptrs)}")
        # The results block ($112C-$1180) writes only $302B-$3032/$D000-D007
        # and the $0580/$05B2 text buffers — outside every compared window.

        # 3) emit the sample (post-VBI, pre-this-frame's foreground).
        sample = self.snapshot()

        # 4) this frame's foreground decisions, queued for the next sample.
        if start_seen:
            # $0854 sees $3001 != 0 -> $085C -> $0612 (INIT_GAME) in this
            # frame's foreground; visible from the next sample.
            self._queue.append(("init_game",))
        if console_edge is not None:
            self._queue.append(("toggle", console_edge))
        # attract-timeout window check ($07A8-$07B7): high byte $01-$7F ->
        # zero + JMP ($000A).  In attract the foreground iteration is ~3
        # frames (the $086A music wait burns two $14 ticks), so the check
        # runs on a 3-frame cadence; the phase is calibrated against the
        # goldens (one window entry exists in the whole set).  While a
        # console key is held the foreground parks in the release-wait loop
        # and does not check.
        hi = (self.tout >> 8) & 0xFF
        parked = (not vbi_full) and not start_seen
        if not parked and 0x01 <= hi <= 0x7F:
            already = any(op[0] == "init_attract" for op in self._queue)
            if not already and (f - self.fg_check_phase) % 3 == 0:
                self._queue.append(("init_attract",))
        self.frame = f + 1
        return sample

    # --------------------------------------------------------- round end ---
    def _round_end(self) -> None:
        """$1056-$112B, in code order."""
        # best-score copy, X=1 then X=0 ($1056-$1086): whole-triple
        # lexicographic compare; the copy runs when the high pair is
        # greater, else when equal and the mid pair is greater, else when
        # both are equal and the low pair is >= (the == case copies
        # identical bytes — a no-op).
        for x in (1, 0):
            s_hi, s_mid, s_lo = self.scores[x], self.scores[2 + x], self.scores[4 + x]
            b_hi, b_mid, b_lo = self.best[2], self.best[1], self.best[0]
            copy = False
            if s_hi > b_hi:
                copy = True
            elif s_hi == b_hi:
                if s_mid > b_mid:
                    copy = True
                elif s_mid == b_mid and s_lo >= b_lo:
                    copy = True
            if copy:
                # $04CA<-C0+X, $04C9<-C2+X, $04C8<-C4+X
                self.best = [s_lo, s_mid, s_hi]
        # INC $30A6 ($1089)
        self.t30a6 = (self.t30a6 + 1) & 0xFF
        # threshold re-arm: $30AE=$05, $30AF=$00, then += BCD $45, $30A6
        # times ($108C-$10AE, SED/CLD around the loop).
        lo, hi = THRESH_BASE, 0
        for _ in range(self.t30a6):
            lo, c = add_bcd(lo, BONUS_STEP)
            hi, _ = add_bcd(hi, c)
        self.thr = [lo, hi]
        # qualification flags ($10B0-$10CC): X=1 then X=0; clear flag[X],
        # then set it when score[C0+X] > thr[$30AF], or equal and
        # score[C2+X] >= thr[$30AE].
        for x in (1, 0):
            self.qual[x] = 0
            s_hi, s_mid = self.scores[x], self.scores[2 + x]
            if s_hi > self.thr[1] or (s_hi == self.thr[1] and s_mid >= self.thr[0]):
                self.qual[x] = 1
        # timeout re-arm $8F00 happens BEFORE the branch ($10CF-$10D6).
        self.tout = TIMEOUT_INIT
        if self.qual[0] or self.qual[1]:
            # bonus branch ($10E1-$1124): zero the timeout high byte, raise
            # the threshold by BCD $45, print "NEXT BONUS TIME AT " + the
            # new threshold digits, re-arm $3087=$30, mode stays 0.
            self.tout &= 0x00FF          # $10E3 STA $04CD (low stays $00)
            lo, hi = self.thr
            lo, c = add_bcd(lo, BONUS_STEP)
            hi, _ = add_bcd(hi, c)
            self.thr = [lo, hi]
            msg = bytearray(26)
            msg[0:19] = bytes(b - _MSG_SBC for b in BONUS_MSG)
            for i, b in enumerate((hi, lo, 0)):      # $1109-$1117 via $1260
                msg[19 + 2 * i] = (b >> 4) | _DIGIT_BASE
                msg[19 + 2 * i + 1] = (b & 0x0F) | _DIGIT_BASE
            self.msg = msg
            self.t3087 = 0x30           # $111C
            self.mode = 0               # $1121 (already 0; the code writes it)
        else:
            # no-bonus path ($1126): back to attract; the message row and
            # the scores/best persist (cleared only by the next INIT_SHARED).
            self.mode = 1               # $1128

    # ---------------------------------------------------------- snapshot ---
    def snapshot(self) -> dict:
        return {
            "os": bytes(
                list(self.scores) + [self.mode, self.player_sel,
                                     self.best[0], self.best[1], self.best[2],
                                     self.cb,
                                     self.tout & 0xFF, (self.tout >> 8) & 0xFF,
                                     self.level, self.cf]),
            "blk_hard": bytes([self.t3087, self.t3088, self.t3089,
                               self.t30a6,
                               self.qual[0], self.qual[1],
                               self.thr[0], self.thr[1]]),
            "msg": bytes(self.msg),
            "rank": bytes(self.rank),
            "title": bytes(self.title),
            "ptrs": bytes(self.ptrs),
            "px": bytes(self.px),
        }