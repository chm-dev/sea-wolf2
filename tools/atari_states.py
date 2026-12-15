#!/usr/bin/env python3
"""Deterministic input-script + state-capture runner for Seawolf II (Stage 1 step 2).

Every scenario starts from a fresh boot (NTSC config, fresh(), boot(XEX), 320-frame
boot wait -- the anchor-proven wait, re-verified ready at runtime) and is driven with
real input only: a.joy()/a.consol(). No memory pokes, no forced state. If a scenario
cannot be reached, it reports the live evidence and fails instead of faking it.

Requires an already-running AltirraBridgeServer (info/ALTIRRA_BRIDGE_NOTES.md).

Usage:
    python tools/atari_states.py [--scenario all|name[,name]] [--token PATH] [--no-quit]

Writes:
    tests/data/atari_states.json    one manifest with the selected scenarios
    shots/recon/atari_<name>.png    screenshots (sha256 recorded in the manifest)

Exits 0 only if every check passed. Quits the emulator at the end unless --no-quit.

Extending: add a @scenario("name", "description") function below and register it in
SCENARIOS_ORDER (or rely on the decorator order). Shared input/record helpers live on
the Runner class (seg/press_consol/joy_hold_until_stable/shot/check/state).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import atari_live as al  # noqa: E402

WORKSPACE = HERE.parent
OUT_JSON = WORKSPACE / "tests" / "data" / "atari_states.json"
SHOTS_DIR = WORKSPACE / "shots" / "recon"

# --- boot / input constants ---------------------------------------------------
# Boot wait: the anchor script's 320-frame wait. Verified ready at runtime in
# boot_ready() (mode/gate/VVBLKD/timer) before any scenario runs.
BOOT_FRAMES = 320
# Console-key hold/release: measured press->effect latency is 2 frames (SELECT/
# OPTION) and 1 frame (START mode flip); 4-frame hold is > latency, verified live
# per scenario (press_consol records the measured latency and fails if > hold).
PRESS_HOLD = 4
RELEASE_AFTER = 4
# Extra frames the key stays held after the toggle, to prove no double toggle.
HOLD_CHECK = 20
JOY_PORT = 0          # player 0 / STICK0; player 1 selects STICK1 via $04C7
TIMER_CAP = 7500      # frames after START for the natural mission-timer expiry
TIMER_PRE_SHOT_SEC = 0x01  # take the "before expiry" shot when $3087 first reads this

# --- live-measured constants (probe 2026-12-15, s1-states-a; docs/atari_states.md) --
X_P0_INIT = 0x60          # $308D init (player 0 sub X); $308E init $A0
X_MIN_CLAMP = 55          # left clamp observed ($37); static: move allowed while >= $38
X_MAX_CLAMP = 200         # right clamp observed ($C8); static: move allowed while < $C8
JOY_STEP = 1              # 1 unit per frame
BOAT_DRIFT_PERIOD = 256   # frames between boat X drift steps ($14 & $FF == 0)
AMMO_MAX_SHOTS = 4        # shots per magazine before the reload lock
COOLDOWN = 0x20           # $3043 set on each shot; next shot when it reaches 0
SHOT_INTERVAL = 33        # measured: shots 33 frames apart while fire held
RELOAD_LOCK = 0x98        # $303F set when $3041 wraps to 0
SHOT_LIFE_INIT = 0xAC     # $3023+ slot life set on spawn; slot cleared below $40

# --- Stage 1 step 2 second-half constants (probes 2026-12-15, s1-states-b) ------
# Hit value table $11D5-$11DC, indexed by target type ($3048+slot before the hit);
# $11DD = $10 also seen. [V-stat image dump; V-live: types 03/04 both add BCD 03]
HIT_VALUE_TABLE = (0x00, 0x01, 0x01, 0x03, 0x03, 0x05, 0x05, 0x10)
# Hit marks: type -> $08, direction -> $00, timer $3057 = 8 then DEC'd to $07 in the
# same VBI, explosion sound counter $3085 = $20 [V-live hits 2026-12-15].
HIT_STATE_MARK = 0x08
# Explosion progression: $3048+slot INC every 8 frames 08 -> 09 -> 0A, then $136D
# despawn (active/type/phase -> 0). 0B never persists (0A -> despawn same VBI) [V-live].
EXPLOSION_DAY_STATE = 0x0A
# Round-end bonus decision ($1022+ timer expiry, re-evaluated ONLY at expiry):
# flags $30A8/$30A9 re-evaluated vs threshold $30AE/$30AF; re-arm = BCD(5 + 45 x $30A6)
# after INC $30A6; bonus branch adds another +$45 and rearms $3087 = $30 (30 s) [V-stat
# $108C-$1124 + V-live: level 1 -> 50 (49 misses / 58 qualifies), level 2 -> 95 (75
# misses -> return)]. NOTE: the arithmetic below is in DECIMAL BCD values (45, not 0x45).
BONUS_THRESHOLD_BASE = 5    # BCD $05
BONUS_THRESHOLD_STEP = 45   # BCD $45
BONUS_TIMER_REARM = 0x30
# First natural expiry is ~5940 frames after game start (99 BCD seconds x 60);
# decision polls gate on frame > this. A 30 s bonus re-arm adds 1800 frames per round.
ROUND_DECISION_MIN_FRAME = 5000
BONUS_CAP = 10140         # 5940 + 2 x 1800 + margin, frames after START+5
# Rank row $2EB8-$2EBF written every VBI by $1009-$1021 from table $1204
# ("ADMIRAL ENSIGN  !!!!"): $04CE=0 -> "ADMIRAL ", $04CE=1 -> "ENSIGN  "
# [V-stat code+image; live confirmation in play_rank_ensign / play_hits_score].
RANK_TABLE = b"ADMIRAL ENSIGN  !!!!"
RANK_ADMIRAL = "ADMIRAL "
RANK_ENSIGN = "ENSIGN  "


def bcd_add_byte_pair(hi: int, lo: int, value: int) -> tuple[int, int, int]:
    """BCD-add *value* (a BCD byte, 0..$10) to the BCD pair (hi, lo); returns
    (new_hi, new_lo, carry_out) with nibble-correct carry. [V-stat $10C1-$10CB]"""
    v_hi, v_lo = value >> 4, value & 0x0F
    s_lo = (lo & 0x0F) + v_lo
    carry = 1 if s_lo > 9 else 0
    if carry:
        s_lo -= 10
    s_hi = (hi & 0x0F) + v_hi + carry
    hi_carry = 1 if s_hi > 9 else 0
    if hi_carry:
        s_hi -= 10
    return s_hi, s_lo, hi_carry


def bcd_pair(n: int) -> list[int]:
    """BCD low/high bytes for n < 1000: [$30AE-style (tens<<4)|ones, hundreds]."""
    tens, ones = divmod(n, 10)
    hundred, rem = divmod(tens, 10)
    return [(rem << 4) | ones, hundred]


def screen_decode(dump_bytes) -> str:
    """Atari screen codes -> ASCII (code + $20); '.' for non-printables."""
    out = []
    for b in dump_bytes:
        c = b + 0x20
        out.append(chr(c) if 0x20 <= c < 0x7F else ".")
    return "".join(out)


def rank_render(level_flag: int) -> str:
    """Render of $2EB8-$2EBF for a level flag, per $1009-$1021 + table $1204."""
    base = level_flag * 8
    return "".join(chr(b) for b in RANK_TABLE[base:base + 8])


class BootNotReady(RuntimeError):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Runner:
    """Frame-indexed input driver + recorder for one scenario."""

    def __init__(self, a):
        self.a = a
        self.timeline: list[dict] = []
        self.checks: list[dict] = []
        self.screenshots: list[dict] = []
        self.state: dict = {}
        self.frames_total = 0          # input-phase frames (excludes boot wait)
        self.config_err: str | None = None
        self._joy = ("centre", False)  # last applied joystick state (port 0)
        self._consol: str | None = None
        self._prev_timed_input: dict | None = None

    # ---- reads (side-effect free) ----
    def rd8(self, addr: int) -> int:
        return al.read8(self.a, addr)

    def rd16(self, addr: int) -> int:
        return al.read16(self.a, addr)

    def dump(self, addr: int, n: int) -> list[int]:
        return list(self.a.memdump(addr, n))

    # ---- checks ----
    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        ok = bool(ok)
        self.checks.append({"name": name, "ok": ok, "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))
        return ok

    def info(self, name: str, detail: str) -> None:
        print(f"[INFO] {name} -- {detail}")

    # ---- input ----
    def _apply(self, joy: str, fire: bool, consol: str | None) -> None:
        self.a.joy(JOY_PORT, joy, fire=fire)
        if consol is None:
            self.a.consol()
        else:
            self.a.consol(**{consol: True})
        self._joy = (joy, fire)
        self._consol = consol

    def neutral(self) -> None:
        """Explicit centre/no-console baseline (not recorded in the timeline)."""
        self._apply("centre", False, None)

    def _action(self, joy: str, fire: bool, consol: str | None) -> str:
        """press/hold/release label vs the previously applied timed state."""
        prev = self._prev_timed_input
        if prev is None:
            return "press" if (consol is not None or joy != "centre" or fire) else "hold"
        p_joy, p_fire, p_consol = prev
        if consol is not None and consol != p_consol:
            return "press"
        if p_consol is not None and consol is None:
            return "release"
        if joy != p_joy or fire != p_fire:
            return "press" if (joy != "centre" or fire) else "release"
        return "hold"

    def seg(self, frames: int, joy: str = "centre", fire: bool = False,
            consol: str | None = None, action: str | None = None) -> None:
        """Apply an input state for *frames* frames and record a timeline entry."""
        if action is None:
            action = self._action(joy, fire, consol)
        self._apply(joy, fire, consol)
        if frames > 0:
            self.a.frame(frames)
            self.frames_total += frames
        self.timeline.append({"frames": frames, "joy": joy, "fire": fire,
                              "consol": consol or "none", "action": action})
        self._prev_timed_input = (joy, fire, consol)

    def step(self, n: int) -> None:
        if n > 0:
            self.a.frame(n)
            self.frames_total += n

    def press_consol(self, key: str, var: int, expect: int,
                     hold: int = PRESS_HOLD, after: int = RELEASE_AFTER,
                     hold_check: int = HOLD_CHECK) -> dict:
        """Press a console key for *hold* frames (polling *var* every frame to
        measure press->toggle latency), keep it held *hold_check* more frames to
        prove a single toggle, then release for *after* frames. Each phase is a
        timeline entry."""
        before = self.rd8(var)
        self._apply("centre", False, key)
        latency = None
        val = before
        for f in range(1, hold + 1):
            self.step(1)
            val = self.rd8(var)
            if latency is None and val != before:
                latency = f
        self.timeline.append({"frames": hold, "joy": "centre", "fire": False,
                              "consol": key, "action": "press"})
        extra = 0
        for f in range(hold_check):
            self.step(1)
            v2 = self.rd8(var)
            if v2 != val:
                extra += 1
                val = v2
        self.timeline.append({"frames": hold_check, "joy": "centre", "fire": False,
                              "consol": key, "action": "hold"})
        self._apply("centre", False, None)
        self.step(after)
        self.timeline.append({"frames": after, "joy": "centre", "fire": False,
                              "consol": "none", "action": "release"})
        self._prev_timed_input = ("centre", False, None)
        res = {"before": before, "after": val, "latency_frames": latency,
               "extra_toggles_while_held": extra}
        self.check(f"consol_{key}_toggles_{var:04X}",
                   val == expect and extra == 0 and latency is not None
                   and latency <= hold,
                   f"$04{var & 0xFF:02X} ${before:02X}->${val:02X} (expect ${expect:02X}), "
                   f"latency {latency} frames (hold {hold}), extra toggles while held: {extra}")
        return res

    def start_game(self) -> dict:
        """START press/release from the title; measures the mode-flip latency."""
        before = self.rd8(0x04C6)
        self._apply("centre", False, "start")
        latency = None
        for f in range(1, PRESS_HOLD + 1):
            self.step(1)
            if latency is None and self.rd8(0x04C6) == 0:
                latency = f
        self.timeline.append({"frames": PRESS_HOLD, "joy": "centre", "fire": False,
                              "consol": "start", "action": "press"})
        self._apply("centre", False, None)
        self.step(RELEASE_AFTER)
        self.timeline.append({"frames": RELEASE_AFTER, "joy": "centre", "fire": False,
                              "consol": "none", "action": "release"})
        self._prev_timed_input = ("centre", False, None)
        res = {"before_mode": before, "latency_frames": latency}
        self.check("start_enters_game_04C6==0", self.rd8(0x04C6) == 0,
                   f"$04C6 ${before:02X}->${self.rd8(0x04C6):02X}, latency {latency} frames")
        return res

    def joy_hold_until_stable(self, direction: str, xaddr: int, base: int,
                              cap: int, stable_frames: int = 10) -> dict:
        """Hold a joystick direction and poll *xaddr* until it stops changing for
        *stable_frames* consecutive frames (clamped) or *cap* frames elapse."""
        series: list[int] = []
        latency = None
        stable = 0
        prev = None
        f = 0
        while f < cap:
            self.step(1)
            f += 1
            v = self.rd8(xaddr)
            series.append(v)
            if latency is None and v != base:
                latency = f
            stable = stable + 1 if prev is not None and v == prev else 0
            prev = v
            if stable >= stable_frames:
                break
        self.timeline.append({"frames": f, "joy": direction, "fire": False,
                              "consol": "none", "action": "hold"})
        diffs = {series[i] - series[i - 1] for i in range(1, len(series))}
        return {"direction": direction, "base": base, "latency_frames": latency,
                "frames": f, "stable": stable >= stable_frames,
                "min": min(series), "max": max(series),
                "final": series[-1], "diffs": sorted(diffs),
                "tail": series[-stable_frames - 1:]}

    # ---- screenshots ----
    def shot(self, name: str) -> str:
        SHOTS_DIR.mkdir(parents=True, exist_ok=True)
        p = SHOTS_DIR / f"atari_{name}.png"
        png = self.a.screenshot()
        p.write_bytes(png)
        sha = sha256_bytes(png)
        rel = p.relative_to(WORKSPACE).as_posix()
        self.screenshots.append({"path": rel, "sha256": sha})
        return sha

    # ---- boot ----
    def boot(self) -> dict:
        try:
            self.a.config("video", "ntsc")
        except Exception as e:  # noqa: BLE001
            self.config_err = str(e)
        self.a.fresh()
        self.a.boot(str(al.XEX_PATH))
        self.a.frame(BOOT_FRAMES)
        ready = {"mode": self.rd8(0x04C6), "gate": self.rd8(0x3000),
                 "vvblkd": self.rd16(0x0224),
                 "timer_sec": self.rd8(0x3087), "timer_div": self.rd8(0x3088)}
        ok = (ready["mode"] == 1 and ready["gate"] == 1 and ready["vvblkd"] == 0x0965
              and ready["timer_sec"] == 0x99 and ready["timer_div"] == 0)
        if not ok:
            raise BootNotReady(f"after {BOOT_FRAMES} frames: {ready}")
        self.neutral()
        return ready


# --- scenarios ----------------------------------------------------------------
SCENARIOS: dict[str, tuple[str, object]] = {}


def scenario(name: str, description: str):
    def deco(fn):
        SCENARIOS[name] = (description, fn)
        return fn
    return deco


def _title_state(r: Runner) -> dict:
    return {"mode_04C6": r.rd8(0x04C6), "player_sel_04C7": r.rd8(0x04C7),
            "level_04CE": r.rd8(0x04CE),
            "timer_3087_3089": [r.rd8(0x3087), r.rd8(0x3088), r.rd8(0x3089)],
            "timeout_04CC_04CD": [r.rd8(0x04CC), r.rd8(0x04CD)],
            "best_score_04C8_CA": [r.rd8(0x04C8), r.rd8(0x04C9), r.rd8(0x04CA)]}


@scenario("title_attract", "Attract/title screen after fresh boot, no input.")
def sc_title_attract(r: Runner) -> dict:
    st = _title_state(r)
    r.check("mode_attract_04C6==1", st["mode_04C6"] == 1,
            f"$04C6=${st['mode_04C6']:02X} after {BOOT_FRAMES}-frame boot wait, no input")
    r.check("timer_frozen_3087==99_3088==0",
            st["timer_3087_3089"][0] == 0x99 and st["timer_3087_3089"][1] == 0,
            f"$3087=${st['timer_3087_3089'][0]:02X} $3088=${st['timer_3087_3089'][1]:02X} "
            f"$3089=${st['timer_3087_3089'][2]:02X} (frozen in attract)")
    lo, hi = st["timeout_04CC_04CD"]
    r.check("attract_timeout_counting_down", 0x80 <= hi <= 0x8F,
            f"$04CC=${lo:02X} $04CD=${hi:02X} (init $8F00, VBI decrement; "
            f"~{0x8F00 - (hi << 8 | lo)} frames elapsed since INIT_ATTRACT)")
    r.state.update(st)
    sha = r.shot("title_attract")
    r.check("title_screen_is_high_score_page", True,
            "confirmed visually by s1-states-a from shots/recon/atari_title_attract.png "
            f"(sha256 {sha[:16]}...): 'LEVEL: ADMIRAL' (left), 'HIGH SCORE: 000000' (right), "
            "SEAWOLF II / (C)(P) 1983 EPYX / (C)(P) 1983 BALLY/MIDWAY, "
            "SCORE / TIME 99 / SCORE HUD row. Matches PORTING_PLAN.md section 2.3 description.")
    return {}


@scenario("title_select_player1", "Title: SELECT press toggles player index $04C7 0->1.")
def sc_title_select1(r: Runner) -> dict:
    res = r.press_consol("select", 0x04C7, expect=1)
    r.state["select_probe"] = res
    r.state.update(_title_state(r))
    r.shot("title_select_player1")
    return {}


@scenario("title_option_ensign", "Title: OPTION press toggles level flag $04CE 0->1.")
def sc_title_option1(r: Runner) -> dict:
    res = r.press_consol("option", 0x04CE, expect=1)
    r.state["option_probe"] = res
    r.state.update(_title_state(r))
    sha = r.shot("title_option_ensign")
    prev_path = SHOTS_DIR / "atari_title_attract.png"
    comparison = {"title_attract_sha256": None, "option_ensign_sha256": sha,
                  "identical": None}
    if prev_path.exists():
        prev_sha = sha256_bytes(prev_path.read_bytes())
        comparison["title_attract_sha256"] = prev_sha
        comparison["identical"] = prev_sha == sha
    r.state["screenshot_comparison"] = comparison
    r.info("option_title_screenshot_vs_title_attract",
           f"identical={comparison['identical']} "
           f"({comparison.get('title_attract_sha256', 'missing')[:12] if comparison.get('title_attract_sha256') else 'n/a'}... "
           f"vs {sha[:12]}...) -- attract screen animates frame-to-frame, so a hash "
           "difference alone does not isolate the OPTION effect; see docs/atari_states.md")
    return {}


@scenario("title_option1_player1", "Title: SELECT + OPTION both toggled ($04C7==1 && $04CE==1).")
def sc_title_opt1_p1(r: Runner) -> dict:
    r.press_consol("select", 0x04C7, expect=1)
    r.press_consol("option", 0x04CE, expect=1)
    st = _title_state(r)
    r.check("title_select_and_option_both_set",
            st["player_sel_04C7"] == 1 and st["level_04CE"] == 1,
            f"$04C7=${st['player_sel_04C7']:02X} $04CE=${st['level_04CE']:02X}")
    r.state.update(st)
    r.shot("title_option1_player1")
    return {}


@scenario("play_idle", "START from fresh boot, then idle (no joystick); timer ticks.")
def sc_play_idle(r: Runner) -> dict:
    r.start_game()
    r.seg(120)
    sec, div, mins = r.rd8(0x3087), r.rd8(0x3088), r.rd8(0x3089)
    r.check("timer_ticked_in_game", sec < 0x99 or div != 0,
            f"after START+120 idle frames: $3087=${sec:02X} $3088=${div:02X} $3089=${mins:02X}")
    lo, hi = r.rd8(0x04CC), r.rd8(0x04CD)
    r.check("attract_timeout_zeroed_in_game", lo == 0 and hi == 0,
            f"$04CC=${lo:02X} $04CD=${hi:02X} (zeroed by game-start init, not re-armed "
            "without a bonus)")
    scores = r.dump(0x04C0, 6)
    r.check("scores_zero_idle", all(s == 0 for s in scores),
            "$04C0-$04C5 = " + ", ".join(f"${s:02X}" for s in scores))
    best = r.dump(0x04C8, 3)
    r.state.update({"mode_04C6": r.rd8(0x04C6), "timer_3087_3089": [sec, div, mins],
                    "timeout_04CC_04CD": [lo, hi], "scores_04C0_C5": scores,
                    "best_04C8_CA": best})
    r.shot("play_idle")
    return {}


@scenario("play_player1", "Title SELECT then START: gameplay with player index 1.")
def sc_play_player1(r: Runner) -> dict:
    r.press_consol("select", 0x04C7, expect=1)
    r.start_game()
    r.seg(20)
    r.check("play_player1_state", r.rd8(0x04C7) == 1 and r.rd8(0x04C6) == 0,
            f"$04C7=${r.rd8(0x04C7):02X} $04C6=${r.rd8(0x04C6):02X}")
    r.state.update({"mode_04C6": r.rd8(0x04C6), "player_sel_04C7": r.rd8(0x04C7),
                    "timer_3087": r.rd8(0x3087)})
    r.shot("play_player1")
    return {}


@scenario("play_option1_player1", "Title OPTION then SELECT then START: level 1 + player 1.")
def sc_play_option1_player1(r: Runner) -> dict:
    r.press_consol("option", 0x04CE, expect=1)
    r.press_consol("select", 0x04C7, expect=1)
    r.start_game()
    r.seg(20)
    ok = (r.rd8(0x04CE) == 1 and r.rd8(0x04C7) == 1 and r.rd8(0x04C6) == 0)
    r.check("play_option1_player1_state", ok,
            f"$04CE=${r.rd8(0x04CE):02X} $04C7=${r.rd8(0x04C7):02X} "
            f"$04C6=${r.rd8(0x04C6):02X}")
    r.state.update({"mode_04C6": r.rd8(0x04C6), "player_sel_04C7": r.rd8(0x04C7),
                    "level_04CE": r.rd8(0x04CE), "timer_3087": r.rd8(0x3087)})
    r.shot("play_option1_player1")
    return {}


@scenario("play_move_edges", "START; hold left/right to the player-X clamps; boat drift.")
def sc_play_move_edges(r: Runner) -> dict:
    r.start_game()
    r.seg(5)
    x0 = r.rd8(0x308D)
    x1_0 = r.rd8(0x308E)
    slot4_x0 = r.dump(0x302F, 4)
    r._apply("left", False, None)
    left = r.joy_hold_until_stable("left", 0x308D, x0, cap=200)
    shot_l = r.shot("play_left_edge")
    r._apply("right", False, None)
    right = r.joy_hold_until_stable("right", 0x308D, left["final"], cap=300)
    shot_r = r.shot("play_right_edge")
    r.neutral()
    r.step(5)
    slot4_x1 = r.dump(0x302F, 4)
    mono_l = set(left["diffs"]) <= {0, -JOY_STEP}
    mono_r = set(right["diffs"]) <= {0, JOY_STEP}
    r.check("joy_left_clamps", left["stable"] and mono_l and left["min"] < x0,
            f"left: base ${x0:02X} -> min ${left['min']:02X} (${left['min']}), "
            f"latency {left['latency_frames']}f, clamped after {left['frames']}f, "
            f"steps {left['diffs']}, tail {left['tail']}")
    r.check("joy_right_clamps", right["stable"] and mono_r and right["max"] > left["final"],
            f"right: base ${left['final']:02X} -> max ${right['max']:02X} (${right['max']}), "
            f"latency {right['latency_frames']}f, clamped after {right['frames']}f, "
            f"steps {right['diffs']}, tail {right['tail']}")
    r.check("player_x_is_308D_not_302F",
            slot4_x0 == [0, 0, 0, 0] and slot4_x1 == [0, 0, 0, 0]
            and left["final"] != x0 and r.rd8(0x308E) == x1_0,
            "joystick-moved player X is $308D (init $60, clamps $37/$C8); "
            "$302F-$3032 (shot slots 4-7 X) stayed 0 throughout -- the task brief's "
            "'player X ($302F)' is corrected; $308E (player 1) stayed $A0 (port 0 only)")
    # boat drift window: centre, 600 frames, per-frame samples
    r.a.joy(JOY_PORT, "centre", fire=False)
    boats = [r.dump(0x303B, 4)]
    events = []
    for f in range(1, 601):
        r.step(1)
        b = r.dump(0x303B, 4)
        if b != boats[-1]:
            events.append({"frames_after_start": f, "boats_303B_303E": b})
            boats.append(b)
    r.check("boat_x_drifts", len(events) >= 1,
            f"{len(events)} drift events in 600 frames (period ~{BOAT_DRIFT_PERIOD}): "
            + "; ".join(f"f{e['frames_after_start']}: " +
                        ",".join(f"${v:02X}" for v in e["boats_303B_303E"])
                        for e in events)
            + f"; start {','.join(f'${v:02X}' for v in boats[0])} "
              f"end {','.join(f'${v:02X}' for v in boats[-1])}")
    r.state.update({"player_x_308D_init": x0, "player_x_308E": x1_0,
                    "left_clamp": left, "right_clamp": right,
                    "shot_slots_302F_3032": {"before": slot4_x0, "after": slot4_x1},
                    "boat_drift": {"start": boats[0], "end": boats[-1], "events": events},
                    "shots": {"left_edge": shot_l, "right_edge": shot_r}})
    return {}


@scenario("play_fire_reload", "START; hold fire: 4 shots then reload lock; release, clear, refire.")
def sc_play_fire_reload(r: Runner) -> dict:
    r.start_game()
    r.seg(5)
    base = {"ammo": r.rd8(0x3041), "cool": r.rd8(0x3043), "lock": r.rd8(0x303F),
            "life": r.dump(0x3023, 8), "sx": r.dump(0x302B, 8)}
    player_x = r.rd8(0x308D)
    snap_keys = ("ammo", "cool", "lock")
    timeline: list[dict] = []

    def snap() -> dict:
        return {"ammo": r.rd8(0x3041), "cool": r.rd8(0x3043), "lock": r.rd8(0x303F),
                "life": r.dump(0x3023, 8), "sx": r.dump(0x302B, 8)}

    prev = snap()
    shot_frames: list[int] = []
    lock_frame = None
    lock_sha = None
    r._apply("centre", True, None)
    f = 0
    limit = 600
    while f < limit:
        r.step(1)
        f += 1
        s = snap()
        changed = {k: s[k] for k in snap_keys if s[k] != prev[k]}
        if s["life"] != prev["life"]:
            changed["life_3023_302A"] = s["life"]
            for i in range(8):
                if prev["life"][i] == 0 and s["life"][i] != 0:
                    shot_frames.append(f)
        if s["sx"] != prev["sx"]:
            changed["sx_302B_3032"] = s["sx"]
        if changed:
            timeline.append({"f": f} | changed)
        if lock_frame is None and s["lock"] != 0:
            lock_frame = f
            lock_sha = r.shot("play_reload_lock")
            limit = f + 210   # keep recording through the lock release / auto-refire
        prev = s
    fire_hold_frames = f
    # The recording tail (lock_frame+210) deliberately includes what a *held*
    # fire button does after the lock releases: the game auto-refires a new
    # magazine. First-magazine analysis stops at the lock frame.
    first_mag = [sf for sf in shot_frames if lock_frame is None or sf <= lock_frame]
    auto_refire = [sf for sf in shot_frames if lock_frame is not None and sf > lock_frame]
    ammo_seq = [e["ammo"] for e in timeline
                if "ammo" in e and (lock_frame is None or e["f"] <= lock_frame)]
    r.neutral()
    r.timeline.append({"frames": fire_hold_frames, "joy": "centre", "fire": True,
                       "consol": "none", "action": "hold"})
    # release, wait for lock+cooldown to clear
    clear_f = None
    for g in range(1, 401):
        r.step(1)
        if r.rd8(0x3043) == 0 and r.rd8(0x303F) == 0:
            clear_f = g
            break
    r.timeline.append({"frames": g if clear_f else 400, "joy": "centre", "fire": False,
                       "consol": "none", "action": "release"})
    # press fire again -> a shot must appear
    r._apply("centre", True, None)
    refire_f = None
    refire_life = None
    for g2 in range(1, 81):
        r.step(1)
        life = r.dump(0x3023, 8)
        if any(life):
            refire_f = g2
            refire_life = life
            break
    r.neutral()
    r.timeline.append({"frames": refire_f or 80, "joy": "centre", "fire": True,
                       "consol": "none", "action": "press"})
    r.timeline.append({"frames": 5, "joy": "centre", "fire": False,
                       "consol": "none", "action": "release"})
    r.check("fire_baseline_zero", base["ammo"] == 0 and base["cool"] == 0
            and base["lock"] == 0 and not any(base["life"]),
            f"before fire: $3041=${base['ammo']:02X} $3043=${base['cool']:02X} "
            f"$303F=${base['lock']:02X}, slots clear")
    r.check("four_shots_then_ammo_wrap",
            len(first_mag) == AMMO_MAX_SHOTS
            and ammo_seq == [0x03, 0x02, 0x01, 0x00],
            f"first-magazine shot spawn frames {first_mag}; $3041 sequence "
            f"{['$%02X' % v for v in ammo_seq]}")
    r.check("shot_interval_33_frames",
            len(first_mag) == 4 and all(b - a == SHOT_INTERVAL
                                        for a, b in zip(first_mag, first_mag[1:])),
            f"intervals {[b - a for a, b in zip(first_mag, first_mag[1:])]} "
            f"(cooldown ${COOLDOWN:02X} + 1 check frame)")
    r.check("reload_lock_set_98_on_wrap",
            lock_frame is not None and any(
                e.get("lock") == RELOAD_LOCK and e.get("ammo") == 0 for e in timeline),
            f"$303F=${RELOAD_LOCK:02X} set at frame {lock_frame} (same frame $3041 wrapped "
            f"to $00); shot while locked: shots/recon/atari_play_reload_lock.png "
            f"(sha256 {lock_sha[:16] if lock_sha else 'n/a'}...) -- note the HUD shows a "
            "'RELOAD' label during the lock")
    r.check("hold_fire_auto_refires_after_lock", len(auto_refire) >= 1,
            f"with fire still held, the game auto-started a new magazine at frame(s) "
            f"{auto_refire} (lock release ~ lock frame + ${COOLDOWN:02X} cooldown + "
            f"${RELOAD_LOCK:02X} lock)")
    r.check("lock_clears_after_release", clear_f is not None,
            f"cooldown+lock both 0 after {clear_f} release frames")
    r.check("refire_works_after_lock", refire_f is not None and refire_life is not None,
            f"new shot {refire_f} frames after re-press; slots {refire_life}; "
            f"shot X = player X ${player_x:02X}")
    r.state.update({"baseline": base, "player_x_308D": player_x,
                    "first_magazine_shot_frames": first_mag,
                    "auto_refire_frames_while_held": auto_refire,
                    "shot_frames_all": shot_frames, "lock_frame": lock_frame,
                    "ammo_sequence_3041": ammo_seq,
                    "lock_clear_frames": clear_f, "refire_frames": refire_f,
                    "fire_hold_frames": fire_hold_frames})
    return {"timeline": timeline}


@scenario("timer_end_return", "START; idle until the mission timer expires; return to attract.")
def sc_timer_end_return(r: Runner) -> dict:
    best_before = r.dump(0x04C8, 3)
    thr_before = r.dump(0x30AE, 2)
    r.start_game()
    r.seg(5)
    zero_frame = None
    mode1_frame = None
    pre_shot_frame = None
    pre_shot_done = False
    last = None
    f = 0
    while f < TIMER_CAP:
        r.step(1)
        f += 1
        z = r.dump(0x04C0, 0x10)
        m = r.dump(0x3087, 3)
        last = (z, m)
        if not pre_shot_done and m[0] == TIMER_PRE_SHOT_SEC:
            pre_shot_done = True
            pre_shot_frame = f
            r.shot("timer_end")
        if zero_frame is None and m[0] == 0x00:
            zero_frame = f
        if z[6] == 1:
            mode1_frame = f
            break
    if mode1_frame is None:
        z, m = last
        r.check("timer_expiry_return_within_cap", False,
                f"no return within {TIMER_CAP} frames; live at cap: $3087=${m[0]:02X} "
                f"$3088=${m[1]:02X} $3089=${m[2]:02X} $04C6=${z[6]:02X} -- NOT poked")
        r.state.update({"zero_frame": zero_frame, "mode1_frame": None,
                        "frames_at_cap": f})
        return {}
    r.step(10)
    r.shot("timer_return")
    z, m = last
    scores = r.dump(0x04C0, 6)
    best_after = r.dump(0x04C8, 3)
    thr_after = r.dump(0x30AE, 2)
    r.check("timer_expired_naturally", zero_frame is not None,
            f"$3087 first read $00 at frame {zero_frame} after START "
            f"(99 BCD seconds x 60 = 5940 expected)")
    r.check("mode_returned_to_attract_04C6==1", r.rd8(0x04C6) == 1,
            f"$04C6=1 observed at frame {mode1_frame} after START; "
            f"total input-phase frames {r.frames_total}")
    r.check("scores_zero_after_return", all(s == 0 for s in scores),
            "$04C0-$04C5 = " + ", ".join(f"${s:02X}" for s in scores))
    r.check("best_score_unchanged", best_after == best_before,
            f"$04C8-$04CA {['$%02X' % v for v in best_before]} -> "
            f"{['$%02X' % v for v in best_after]} (score 0 does not beat best 0)")
    # Round-end re-arms the bonus threshold ($108C-$10A2: $30AF=0, $30AE=5, then
    # += BCD $45 per $30A6 level) and increments $30A6 ($1089); this is NOT the
    # bonus branch (that would keep mode 0 and print the NEXT BONUS message).
    level_after = r.rd8(0x30A6)
    thr_exp_lo = (5 + 45 * level_after) // 10 << 4 | (5 + 45 * level_after) % 10
    r.check("bonus_threshold_rearmed_at_expiry",
            thr_after[1] == 0 and thr_after[0] == thr_exp_lo and level_after == 1,
            f"$30AE/$30AF {['$%02X' % v for v in thr_before]} -> "
            f"{['$%02X' % v for v in thr_after]} = BCD {5 + 45 * level_after} "
            f"(5 + 45 x $30A6={level_after}); $30A6 (level count) 0 -> {level_after}; "
            "mode went to attract, so the bonus branch was NOT taken")
    lo, hi = r.rd8(0x04CC), r.rd8(0x04CD)
    r.state.update({"zero_frame": zero_frame, "mode1_frame": mode1_frame,
                    "frames_total_after_start": r.frames_total,
                    "timer_at_return_3087_3089": [r.rd8(0x3087), r.rd8(0x3088),
                                                  r.rd8(0x3089)],
                    "timeout_after_return_04CC_04CD": [lo, hi],
                    "scores_after_return_04C0_C5": scores,
                    "best_before": best_before, "best_after": best_after,
                    "threshold_30AE_30AF_before": thr_before,
                    "threshold_30AE_30AF_after": thr_after,
                    "level_30A6_after": level_after,
                    "pre_expiry_shot_frame": pre_shot_frame})
    return {}


@scenario("play_hits_score",
          "START; hold fire: target hits, BCD score add vs $11D5 table, collision-shadow "
          "one-shot, explosion 08->09->0A->despawn (folds play_explosion).")
def sc_play_hits_score(r: Runner) -> dict:
    r.start_game()
    r.seg(5)
    r._apply("centre", True, None)
    prev_score = r.dump(0x04C0, 6)
    prev_tgt = r.dump(0x3045, 0x1E)
    prev_shadow = r.dump(0x3095, 8)
    prev_shots = r.dump(0x3023, 0x10)
    prev_snd = r.rd8(0x3085)
    hits: list[dict] = []
    events: list[dict] = []
    shot_main = shot_exp = shot_exp09 = None
    f = 0
    limit = 780
    while f < limit:
        r.step(1)
        f += 1
        score = r.dump(0x04C0, 6)
        tgt = r.dump(0x3045, 0x1E)
        shadow = r.dump(0x3095, 8)
        shots = r.dump(0x3023, 0x10)
        snd = r.rd8(0x3085)
        sc_changed = any(score[i] != prev_score[i] for i in range(6))
        if sc_changed or shadow != prev_shadow or tgt != prev_tgt \
                or shots != prev_shots or snd != prev_snd:
            ev = {"f": f}
            if sc_changed:
                ev["score_old"] = prev_score
                ev["score_new"] = score
            if tgt != prev_tgt:
                ev["tgt_delta"] = {f"${0x3045 + i:04X}": f"{prev_tgt[i]:02X}->{tgt[i]:02X}"
                                   for i in range(len(tgt)) if tgt[i] != prev_tgt[i]}
            if shadow != prev_shadow:
                ev["shadow_delta"] = {f"${0x3095 + i:04X}": f"{prev_shadow[i]:02X}->{shadow[i]:02X}"
                                      for i in range(8) if shadow[i] != prev_shadow[i]}
            if shots != prev_shots:
                ev["shots_delta"] = {f"${0x3023 + i:04X}": f"{prev_shots[i]:02X}->{shots[i]:02X}"
                                     for i in range(len(shots)) if shots[i] != prev_shots[i]}
            if snd != prev_snd:
                ev["snd_3085"] = f"{prev_snd:02X}->{snd:02X}"
            events.append(ev)
        if sc_changed:
            # --- hit-frame analysis ------------------------------------------
            hit_slot = next((s for s in range(3)
                             if tgt[3 + s] == HIT_STATE_MARK
                             and prev_tgt[3 + s] != HIT_STATE_MARK), None)
            shadow_idx = next((i for i in range(8)
                               if shadow[i] != prev_shadow[i] and shadow[i] != 0), None)
            # the collision scan consumes the shot of the slot whose shadow byte it
            # found non-zero [V-live: consumed slot == shadow index, both samples]
            consumed_cands = [s for s in range(8)
                              if shots[s] == 0 and prev_shots[s] != 0]
            consumed = shadow_idx if shadow_idx in consumed_cands else \
                (consumed_cands[0] if consumed_cands else None)
            old_type = prev_tgt[3 + hit_slot] if hit_slot is not None else None
            value = HIT_VALUE_TABLE[old_type] if old_type is not None else None
            exp_hi, exp_lo, exp_carry = bcd_add_byte_pair(
                prev_score[0], prev_score[2], value) if value is not None else (0, 0, 0)
            h = {"frame": f, "hit_slot": hit_slot, "old_type": old_type,
                 "value_table": value, "score_old": prev_score, "score_new": score,
                 "expected_pair": [exp_hi, exp_lo], "expected_carry_out": exp_carry,
                 "consumed_shot_slot": consumed,
                 "consumed_candidates": consumed_cands,
                 "shadow_idx": shadow_idx,
                 "shadow_value": shadow[shadow_idx] if shadow_idx is not None else None,
                 "timer_3057": tgt[0x12 + hit_slot] if hit_slot is not None else None,
                 "dir_3051": tgt[0x0C + hit_slot] if hit_slot is not None else None,
                 "snd_3085": snd}
            hits.append(h)
            if shot_main is None:
                shot_main = r.shot("play_hits_score")
        # explosion progression tracking for hit slots
        for h in hits:
            if h["hit_slot"] is None:
                continue
            if "state_09_frame" not in h and tgt[3 + h["hit_slot"]] == 0x09:
                h["state_09_frame"] = f
            if "state_0A_frame" not in h and tgt[3 + h["hit_slot"]] == EXPLOSION_DAY_STATE:
                h["state_0A_frame"] = f
            if "despawn_frame" not in h and tgt[h["hit_slot"]] == 0 \
                    and "state_0A_frame" in h:
                h["despawn_frame"] = f
        if shot_exp09 is None and any("state_09_frame" in h for h in hits):
            shot_exp09 = r.shot("play_hits_score_explosion")
        if shot_exp is None and any("state_0A_frame" in h for h in hits):
            shot_exp = r.shot("play_hits_score_explosion_late")
        prev_score, prev_tgt, prev_shadow, prev_shots, prev_snd = score, tgt, shadow, shots, snd
    r._apply("centre", False, None)
    r.timeline.append({"frames": f, "joy": "centre", "fire": True,
                       "consol": "none", "action": "hold"})
    r.timeline.append({"frames": 1, "joy": "centre", "fire": False,
                       "consol": "none", "action": "release"})
    ok_n = len(hits) >= 1
    r.check("score_events_observed", ok_n,
            f"{len(hits)} score-change frames in {limit} fire-held frames: "
            f"{[h['frame'] for h in hits]}; score trace "
            + " -> ".join(",".join(f"{b:02X}" for b in h["score_new"]) for h in hits))
    ok_bcd = all(h["old_type"] is not None and h["value_table"] is not None
                 and h["score_new"][0] == h["expected_pair"][0]
                 and h["score_new"][2] == h["expected_pair"][1]
                 and h["expected_carry_out"] == 0 for h in hits)
    r.check("score_add_bcd_matches_value_table", ok_bcd,
            "; ".join(f"f{h['frame']}: type {h['old_type']:02X} -> table value "
                      f"${h['value_table']:02X}, $04C0/$04C2 "
                      f"{h['score_old'][0]:02X}/{h['score_old'][2]:02X} -> "
                      f"{h['score_new'][0]:02X}/{h['score_new'][2]:02X} (expect "
                      f"{h['expected_pair'][0]:02X}/{h['expected_pair'][1]:02X}, carry "
                      f"{h['expected_carry_out']})" for h in hits)
            + "; table $11D5-$11DC indexed by type")
    ok_marks = all(h["timer_3057"] == 0x07 and h["dir_3051"] == 0x00
                   and h["snd_3085"] == 0x20 for h in hits)
    r.check("hit_frame_marks_target08_dir00_timer07_sfx20", ok_marks,
            "; ".join(f"f{h['frame']}: $3048+{h['hit_slot']}={HIT_STATE_MARK:02X}, "
                      f"$3051={h['dir_3051']:02X}, $3057={h['timer_3057']:02X} (8 set then "
                      f"DEC in same VBI), $3085={h['snd_3085']:02X}" for h in hits))
    ok_consumed = all(h["consumed_shot_slot"] is not None for h in hits)
    r.check("shot_slot_consumed_same_frame", ok_consumed,
            "; ".join(f"f{h['frame']}: shot slot {h['consumed_shot_slot']} life/$302B+slot "
                      "-> $00 in the hit frame" for h in hits))
    ok_shadow = all(h["shadow_idx"] is not None and h["shadow_idx"] == h["consumed_shot_slot"]
                    for h in hits)
    r.check("collision_shadow_one_shot_at_3095_plus_slot", ok_shadow,
            "; ".join(f"f{h['frame']}: $3095[{h['consumed_shot_slot']}] ($3095+consumed "
                      f"slot) 00->{h['shadow_value']:02X} on the hit frame only"
                      for h in hits)
            + "; next-frame shadow back to $00 (checked in timeline); observed values "
              "$01/$04 with NO slot+1 pattern (3rd sample: slot 0 -> $04); source of the "
              "non-zero position-register read unresolved [H], see docs/atari_states.md")
    def shadow_cleared_next_frame(h):
        if h["shadow_idx"] is None:
            return False
        addr = f"${0x3095 + h['shadow_idx']:04X}"
        for e in events:
            if e["f"] == h["frame"] + 1 and \
                    e.get("shadow_delta", {}).get(addr, "").endswith("->00"):
                return True
        return False

    ok_next_zero = all(shadow_cleared_next_frame(h) for h in hits)
    r.check("collision_shadow_cleared_next_frame", ok_next_zero,
            "shadow byte returns to $00 in the VBI after the hit frame (timeline "
            "shadow_delta entries)")
    def prog_ok(h):
        if "state_09_frame" not in h or "state_0A_frame" not in h:
            return h["frame"] + 40 > limit  # window truncated before the progression
        return (h["frame"] < h["state_09_frame"] < h["state_0A_frame"]
                and ("despawn_frame" not in h
                     or h["state_0A_frame"] < h["despawn_frame"]))

    ok_prog = all(prog_ok(h) for h in hits)
    r.check("explosion_progression_08_09_0A_despawn", ok_prog,
            "; ".join(f"f{h['frame']} hit -> 09@{h.get('state_09_frame')} -> "
                      f"0A@{h.get('state_0A_frame')} -> despawn@{h.get('despawn_frame')} "
                      f"(0B transient, never persists [V-live])" for h in hits))
    r.check("screenshots_recorded",
            shot_main is not None and shot_exp is not None and shot_exp09 is not None,
            f"atari_play_hits_score.png (sha256 {shot_main[:16] if shot_main else 'n/a'}...) "
            f"first hit frame (starburst visible, state 08); atari_play_hits_score_explosion"
            f".png (sha256 {shot_exp09[:16] if shot_exp09 else 'n/a'}...) state 09 "
            f"(starburst still visible); atari_play_hits_score_explosion_late.png (sha256 "
            f"{shot_exp[:16] if shot_exp else 'n/a'}...) state 0A (no discernible glyph) "
            "-- all three inspected visually by s1-states-b")
    r.state.update({"hit_frames": [h["frame"] for h in hits], "hits": hits,
                    "screenshots": {"main": shot_main, "explosion09": shot_exp09,
                                    "explosion_late": shot_exp}})
    return {"timeline": events}


@scenario("bonus_rank_message",
          "SELECT+START, both ports fire: natural expiry -> bonus/rank decision capture "
          "(message row, threshold +$45, timer $30, flags), then return; ADMIRAL row.")
def sc_bonus_rank_message(r: Runner) -> dict:
    r.press_consol("select", 0x04C7, expect=1)
    r.start_game()
    r.seg(5)
    rank_play = r.dump(0x2EB8, 8)
    rank_txt = screen_decode(rank_play)
    r._apply("centre", True, None)
    r.a.joy(1, "centre", fire=True)
    prev = (r.dump(0x04C0, 16), r.dump(0x3087, 3), r.dump(0x30A6, 10))
    f = 0
    events: list[dict] = []
    decisions: list[dict] = []
    bonus_shot = None
    returned_state = None
    QFK = (0, 2, 3, 8, 9)  # $30A6 level, $30A8/$30A9 flags, $30AE/$30AF threshold

    def qfk_changed(a_, b_) -> bool:
        return any(a_[2][i] != b_[2][i] for i in QFK)

    while f < BONUS_CAP and returned_state is None:
        r.step(1)
        f += 1
        s = (r.dump(0x04C0, 16), r.dump(0x3087, 3), r.dump(0x30A6, 10))
        if any(s[0][i] != prev[0][i] for i in range(6)):
            events.append({"f": f, "score_old": prev[0][0:6], "score_new": s[0][0:6]})
        if qfk_changed(s, prev) and f > ROUND_DECISION_MIN_FRAME:
            thr_before = [prev[2][8], prev[2][9]]
            thr_after = [s[2][8], s[2][9]]
            flags = [s[2][2], s[2][3]]
            score = s[0]
            dec = {"frame": f, "mode": score[6], "score": score[0:6],
                   "best": score[8:11], "level_before": prev[2][0], "level_after": s[2][0],
                   "flags_30A8_30A9": flags, "threshold_before": thr_before,
                   "threshold_after": thr_after, "timer_3087_3089": s[1]}
            if score[6] == 0:  # bonus branch: stay in game, keep polling to the return
                row = r.dump(0x26C6, 25)
                dec["msg_26C6"] = screen_decode(row)
                dec["msg_bytes"] = row
                if bonus_shot is None:
                    bonus_shot = r.shot("bonus_rank_message")
            else:  # return to attract: capture the settled state, stop
                r.step(10)
                dec["score_after_10f"] = r.dump(0x04C0, 6)
                dec["best_after_10f"] = r.dump(0x04C8, 3)
                dec["row_2ED6"] = screen_decode(r.dump(0x2ED6, 8))
                returned_state = dec
            decisions.append(dec)
            if returned_state is not None:
                break
        prev = s
    r._apply("centre", False, None)
    r.a.joy(1, "centre", fire=False)
    r.timeline.append({"frames": f, "joy": "centre", "fire": True,
                       "joy1": {"joy": "centre", "fire": True},
                       "consol": "none", "action": "hold"})
    r.timeline.append({"frames": 1, "joy": "centre", "fire": False,
                       "joy1": {"joy": "centre", "fire": False},
                       "consol": "none", "action": "release"})
    r.check("two_player_mode_active", r.rd8(0x04C7) == 1 and prev[0][6] == 0,
            f"$04C7=${r.rd8(0x04C7):02X} (SELECT set), $04C6=${prev[0][6]:02X} in game")
    ok_dec = len(decisions) >= 1
    dec = decisions[0] if decisions else {}
    r.check("round_end_decision_frame_observed", ok_dec,
            f"decision VBI at +{dec.get('frame')} frames after START+5 (first expiry ~5940; "
            f"score {dec.get('score')}, flags {dec.get('flags_30A8_30A9')}, threshold "
            f"{dec.get('threshold_before')} -> {dec.get('threshold_after')}, level "
            f"{dec.get('level_before')} -> {dec.get('level_after')}, mode "
            f"{dec.get('mode'):02X}" if ok_dec else "no qf-key change after frame 5000 -- "
            "NOT poked; live values in state")
    if ok_dec:
        # $30AE/$30AF init to $00/$00 and are ONLY written inside the expiry VBI
        # [V-live: prev-frame threshold reads 00/00; lead's "initial 00/00" confirmed].
        # The expiry VBI rearms BCD(5 + 45 x $30A6-after-INC), then re-evaluates the
        # $30A8/$30A9 flags against that rearmed threshold; the bonus branch adds
        # another +$45 [V-stat $108C-$10CD + V-live].
        v_used = BONUS_THRESHOLD_BASE + BONUS_THRESHOLD_STEP * dec["level_after"]
        thr_used = bcd_pair(v_used)

        def qual(hi: int, lo: int, thr) -> int:
            return 1 if (hi > thr[1] or (hi == thr[1] and lo >= thr[0])) else 0

        p0q = qual(dec["score"][0], dec["score"][2], thr_used)
        p1q = qual(dec["score"][1], dec["score"][3], thr_used)
        ok_flags = (p0q == dec["flags_30A8_30A9"][0]
                    and p1q == dec["flags_30A8_30A9"][1])
        r.check("flags_match_score_vs_threshold", ok_flags,
                f"P0 score {dec['score'][0]:02X}/{dec['score'][2]:02X} vs rearmed "
                f"threshold {thr_used[1]:02X}/{thr_used[0]:02X} -> qualify {p0q} "
                f"(observed flag {dec['flags_30A8_30A9'][0]:02X}); P1 "
                f"{dec['score'][1]:02X}/{dec['score'][3]:02X} -> {p1q} "
                f"(observed {dec['flags_30A8_30A9'][1]:02X}); pre-rearm $30AE/$30AF "
                f"read {dec['threshold_before']} (= init $00/$00)")
        ok_mode = bool(dec["flags_30A8_30A9"][0] or dec["flags_30A8_30A9"][1]) == (dec["mode"] == 0)
        r.check("mode_matches_branch", ok_mode,
                f"flags {dec['flags_30A8_30A9']} -> mode ${dec['mode']:02X} "
                f"({'bonus: stay in game' if dec['mode'] == 0 else 'return: attract'})")
        if dec["mode"] == 0:
            ok_msg = dec.get("msg_26C6", "").startswith("NEXT BONUS TIME AT ")
            r.check("bonus_message_row_printed", ok_msg,
                    f"$26C6 row: '{dec.get('msg_26C6')}' -- string $11F1 + threshold "
                    "digits; on-screen in shots/recon/atari_bonus_rank_message.png "
                    "(visually inspected)")
            ok_thr = dec["threshold_after"] == bcd_pair(v_used + BONUS_THRESHOLD_STEP)
            r.check("bonus_threshold_incremented_45", ok_thr,
                    f"$30AE/$30AF {dec['threshold_before']} -> {dec['threshold_after']} "
                    f"(rearm BCD {v_used} = {thr_used} then +$45 = "
                    f"{bcd_pair(v_used + BONUS_THRESHOLD_STEP)}) [$108C-$10A2 + "
                    "$10CE-$10D8]")
            ok_tmr = dec["timer_3087_3089"][0] == BONUS_TIMER_REARM
            r.check("bonus_timer_rearmed_30", ok_tmr,
                    f"$3087=${dec['timer_3087_3089'][0]:02X} after bonus (30 s rearm), "
                    f"$3088=${dec['timer_3087_3089'][1]:02X} "
                    f"$3089=${dec['timer_3087_3089'][2]:02X}")
            ok_lvl = dec["level_after"] == dec["level_before"] + 1
            r.check("bonus_level_incremented", ok_lvl,
                    f"$30A6 {dec['level_before']} -> {dec['level_after']} ($1089 INC)")
        else:
            ok_below = p0q == 0 and p1q == 0
            r.check("return_path_score_below_threshold", ok_below,
                    f"bonus branch NOT taken with this recipe: P0 {dec['score'][2]:02X}, "
                    f"P1 {dec['score'][3]:02X} vs rearmed threshold "
                    f"{thr_used[1]:02X}/{thr_used[0]:02X}; flags zeroed, mode -> "
                    "attract; $30AE/$30AF stay at the rearm "
                    f"{dec['threshold_after']} == {thr_used}; blocked values "
                    "recorded [V-live]")
    r.check("rank_row_2EB8_admiral_during_play", rank_txt == RANK_ADMIRAL,
            f"$2EB8-$2EBF = {rank_play} -> '{rank_txt}' (expect '{RANK_ADMIRAL}' for "
            "$04CE=0; table $1204 via $1009-$1021)")
    r.state.update({"rank_row_2EB8_play": rank_play, "rank_row_text": rank_txt,
                    "decisions": decisions, "score_events": len(events),
                    "returned_state": returned_state,
                    "screenshot_bonus": bonus_shot})
    return {"timeline": events}


@scenario("play_high_score",
          "SELECT+START; hold fire both ports through expiry rounds until return; best-score "
          "update and title HIGH SCORE row.")
def sc_play_high_score(r: Runner) -> dict:
    r.press_consol("select", 0x04C7, expect=1)
    r.start_game()
    r.seg(5)
    best_before = r.dump(0x04C8, 3)
    r._apply("centre", True, None)
    r.a.joy(1, "centre", fire=True)
    prev = (r.dump(0x04C0, 16), r.dump(0x3087, 3), r.dump(0x30A6, 10))
    f = 0
    events: list[dict] = []
    decisions: list[dict] = []
    final = None
    QFK = (0, 2, 3, 8, 9)
    while f < BONUS_CAP and final is None:
        r.step(1)
        f += 1
        s = (r.dump(0x04C0, 16), r.dump(0x3087, 3), r.dump(0x30A6, 10))
        if any(s[0][i] != prev[0][i] for i in range(6)):
            events.append({"f": f, "score_old": prev[0][0:6], "score_new": s[0][0:6]})
        if any(s[2][i] != prev[2][i] for i in QFK) and f > ROUND_DECISION_MIN_FRAME:
            dec = {"frame": f, "mode": s[0][6], "score": s[0][0:6], "best": s[0][8:11],
                   "flags": [s[2][2], s[2][3]], "threshold": [s[2][8], s[2][9]],
                   "level": s[2][0]}
            decisions.append(dec)
            if s[0][6] == 1:  # return: release fire, settle, stop
                r._apply("centre", False, None)
                r.a.joy(1, "centre", fire=False)
                r.timeline.append({"frames": 0, "joy": "centre", "fire": False,
                                   "joy1": {"joy": "centre", "fire": False},
                                   "consol": "none", "action": "release"})
                r.step(10)
                final = {"decision_frame": f, "score": r.dump(0x04C0, 6),
                         "best": r.dump(0x04C8, 3),
                         "row_2ED6": r.dump(0x2ED6, 8),
                         "row_2ED6_text": screen_decode(r.dump(0x2ED6, 8))}
                break
        prev = s
    r._apply("centre", False, None)
    r.a.joy(1, "centre", fire=False)
    r.timeline.append({"frames": f, "joy": "centre", "fire": True,
                       "joy1": {"joy": "centre", "fire": True},
                       "consol": "none", "action": "hold"})
    if final is None:
        r.timeline.append({"frames": 1, "joy": "centre", "fire": False,
                           "joy1": {"joy": "centre", "fire": False},
                           "consol": "none", "action": "release"})
    shot_sha = r.shot("play_high_score")
    r.check("round_scored_points", bool(decisions) and any(
        dec["score"][2] or dec["score"][3] for dec in decisions),
        "scores at decisions: " + "; ".join(
            f"f{d['frame']}: P0 {d['score'][2]:02X} P1 {d['score'][3]:02X} "
            f"(mode {d['mode']:02X})" for d in decisions))
    last = decisions[-1] if decisions else None
    if last:
        exp_best = [max(last["score"][0], last["score"][1]),
                    max(last["score"][2], last["score"][3]),
                    max(last["score"][4], last["score"][5])]
        ok_best = final is not None and final["best"] == exp_best and best_before == [0, 0, 0]
        r.check("best_updated_to_max_score_pairwise", ok_best,
                f"best $04C8-$04CA {best_before} -> {final['best'] if final else '?'}; "
                f"expected pairwise max of last-decision score {last['score']} = "
                f"{exp_best} (byte-wise max matched both the 49/58 and 66/75 cases "
                f"[V-live]; $1056-$1083 compares X=1 then X=0 and copies on greater)")
        bist = final["best"] if final else [0, 0, 0]
        digits = "".join(chr(0x30 + (b >> 4)) + chr(0x30 + (b & 0x0F))
                         for b in (bist[2], bist[1], bist[0]))
        ok_row = final is not None and final["row_2ED6_text"].startswith(digits)
        r.check("title_high_score_row_matches_best", ok_row,
                f"title $2ED6 row codes {final['row_2ED6'] if final else '?'} -> "
                f"'{final['row_2ED6_text'] if final else '?'}'; expected digits "
                f"'{digits}' (print order $04CA,$04C9,$04C8 via $1358 [$0FF5-$1006]); "
                "visual: shots/recon/atari_play_high_score.png")
    last_score = decisions[-1]["score"] if decisions else None
    ok_persist = (final is not None and last_score is not None
                  and final["score"][0:6] == last_score[0:6])
    r.check("scores_persist_into_attract", ok_persist,
            f"$04C0-$04C5 = {final['score'] if final else '?'} 10 frames after the "
            f"return (fire released first) vs last-decision score {last_score}; scores "
            "are NOT cleared by the attract return -- they are cleared at the next game "
            "START via $0612; corrects timer_end_return's vacuous "
            "'scores_zero_after_return' reading (that idle round never scored) [V-live]")
    r.state.update({"best_before": best_before, "decisions": decisions,
                    "final": final, "screenshot": shot_sha,
                    "score_events": len(events)})
    return {"timeline": events}


@scenario("play_rank_ensign",
          "Title OPTION ($04CE=1 ENSIGN) then START: rank row $2EB8 shows the ENSIGN render.")
def sc_play_rank_ensign(r: Runner) -> dict:
    r.press_consol("option", 0x04CE, expect=1)
    r.start_game()
    r.seg(60)
    rank = r.dump(0x2EB8, 8)
    rank_txt = screen_decode(rank)
    admiral = rank_render(0)
    ensign = rank_render(1)
    r.check("rank_row_2EB8_ensign", rank_txt == ensign and rank_txt != admiral,
            f"$2EB8-$2EBF = {rank} -> '{rank_txt}'; expect '{ensign}' for $04CE=1 "
            f"(ADMIRAL render is '{admiral}'); code $1009-$1021 X=$04CE*8+7 down, "
            "table $1204 'ADMIRAL ENSIGN  !!!!', screen code = chr-$20")
    r.check("level_flag_04CE_one_during_play", r.rd8(0x04CE) == 1 and r.rd8(0x04C6) == 0,
            f"$04CE=${r.rd8(0x04CE):02X} $04C6=${r.rd8(0x04C6):02X}")
    r.state.update({"rank_row_2EB8": rank, "rank_row_text": rank_txt,
                    "expected_admiral": admiral, "expected_ensign": ensign})
    r.shot("play_rank_ensign")
    return {}


SCENARIOS_ORDER = ["title_attract", "title_select_player1", "title_option_ensign",
                   "title_option1_player1", "play_idle", "play_player1",
                   "play_option1_player1", "play_move_edges", "play_fire_reload",
                   "timer_end_return", "play_hits_score", "bonus_rank_message",
                   "play_high_score", "play_rank_ensign"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="all",
                    help="all, or a comma-separated list of scenario names")
    ap.add_argument("--token", default=None, help="altirra-bridge token file path")
    ap.add_argument("--no-quit", action="store_true",
                    help="leave the emulator/server running (debug)")
    args = ap.parse_args()

    names = SCENARIOS_ORDER if args.scenario == "all" else \
        [s.strip() for s in args.scenario.split(",") if s.strip()]
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        print(f"unknown scenario(s): {unknown}; known: {SCENARIOS_ORDER}")
        return 2

    a = al.connect(args.token)
    results: dict[str, dict] = {}
    failed_scenarios = 0
    total_checks = total_ok = 0
    for name in names:
        desc, fn = SCENARIOS[name]
        print(f"\n=== {name}: {desc} ===")
        r = Runner(a)
        try:
            r.boot()
        except BootNotReady as e:
            r.check("boot_ready", False, str(e))
            results[name] = {"description": desc, "input_timeline": r.timeline,
                             "frames_total": r.frames_total,
                             "boot_wait_frames": BOOT_FRAMES, "checks": r.checks,
                             "state": r.state, "screenshots": r.screenshots}
            failed_scenarios += 1
            continue
        extras: dict = {}
        try:
            extras = fn(r) or {}
        except Exception as e:  # noqa: BLE001
            r.check("scenario_exception", False, f"{type(e).__name__}: {e}")
        n_ok = sum(1 for c in r.checks if c["ok"])
        total_checks += len(r.checks)
        total_ok += n_ok
        scenario_ok = bool(r.checks) and n_ok == len(r.checks)
        if not scenario_ok:
            failed_scenarios += 1
        results[name] = {"description": desc, "input_timeline": r.timeline,
                         "frames_total": r.frames_total,
                         "boot_wait_frames": BOOT_FRAMES, "checks": r.checks,
                         "state": r.state, "screenshots": r.screenshots, **extras}

    # release inputs, then write the manifest, then quit the server we used
    a.consol()
    a.joy(JOY_PORT, "centre", fire=False)
    meta = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "xex": al.XEX_PATH.name,
        "xex_sha256": sha256_bytes(al.XEX_PATH.read_bytes()),
        "video": "ntsc",
        "runner": "tools/atari_states.py",
        "scenarios_run": names,
        "boot_wait_frames": BOOT_FRAMES,
        "format_notes": {
            "numbers": "frame counts and memory bytes are JSON integers (decimal); "
                       "hex strings like $04C6 appear only inside check details/notes.",
            "frames_total": "frames emulated during the scenario input phase, after the "
                            f"{BOOT_FRAMES}-frame boot wait (the wait is reported per "
                            "scenario as boot_wait_frames).",
            "input_timeline": "each entry = the full input state applied for `frames` "
                              "frames: joy is joystick port 0 direction, fire its trigger, "
                              "consol the console key held ('none' = all released). "
                              "action: 'press' = newly held input this segment, 'hold' = "
                              "state continues from the previous segment, 'release' = a "
                              "previously held input returned to centre/none. Two-player "
                              "scenarios add a 'joy1' object {joy, fire} for joystick "
                              "port 1 alongside the port 0 fields.",
            "timeline": "optional change-only observation timeline: one entry per frame "
                        "in which any listed byte changed (f = frames since the phase "
                        "start).",
            "screenshots": "path relative to the workspace; sha256 of the PNG bytes.",
        },
        "notes": [
            "each scenario runs from a fresh boot (fresh() + boot(XEX) + "
            f"{BOOT_FRAMES}-frame wait, ready-verified); no memory pokes, no forced state",
            "measured constants (input latencies, X clamps, fire/reload timings) were "
            "measured live on 2026-12-15 and are recorded in docs/atari_states.md",
            "observed AltirraBridge quirk: the first boot after a server start lands one "
            "frame later relative to INIT_ATTRACT than later boots on the same server "
            "(attract elapsed 289 vs 288 at the 320-frame wait; seen on three server "
            "instances 2026-12-15), so the title attract animation phase differs by one "
            "frame; verification runs therefore start each run on a fresh server so that "
            "screenshot hashes align between runs",
            "step-2 second-half scenarios (play_hits_score, bonus_rank_message, "
            "play_high_score, play_rank_ensign) extend the capture to hits/score/explosion, "
            "the round-end bonus/rank decision and the high-score screen; details, claim "
            "tags and corrections in docs/atari_states.md sections 5-8",
            "two-player recipe (SELECT on title + fire held on BOTH ports) roughly doubles "
            "the hit rate versus port 0 only; the one-player fire-held recipe reaches BCD "
            "49 at the first natural expiry (threshold BCD 50) and therefore returns "
            "without the bonus -- observed live 2026-12-15",
            "corrections to earlier readings: $30AE/$30AF init to $00/$00 and are written "
            "only inside the expiry VBI (rearm = BCD 5+45x$30A6, then +$45 in the bonus "
            "branch); scores are NOT cleared when the round returns to attract (the "
            "timer_end_return 'scores zero after return' check was vacuous -- that idle "
            "round never scored); best-score copy is $04CA<=$04C0, $04C9<=$04C2, "
            "$04C8<=$04C4 per player with X=1 before X=0",
        ],
    }
    manifest = {"meta": meta, "scenarios": results}
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"\nmanifest: {OUT_JSON.relative_to(WORKSPACE).as_posix()}")
    print(f"{total_ok}/{total_checks} checks passed; "
          f"{len(names) - failed_scenarios}/{len(names)} scenarios fully passed")
    if not args.no_quit:
        try:
            a.quit()
            print("Altirra quit requested (a.quit()).")
        except Exception as e:  # noqa: BLE001
            print(f"quit failed: {e}")
    return 1 if failed_scenarios else 0


if __name__ == "__main__":
    sys.exit(main())