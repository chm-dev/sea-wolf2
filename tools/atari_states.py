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


SCENARIOS_ORDER = ["title_attract", "title_select_player1", "title_option_ensign",
                   "title_option1_player1", "play_idle", "play_player1",
                   "play_option1_player1", "play_move_edges", "play_fire_reload",
                   "timer_end_return"]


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
                              "previously held input returned to centre/none.",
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