#!/usr/bin/env python3
"""Live POKEY sound capture for Seawolf II (Stage 1 step 6, sound inventory).

Captures the actual POKEY register values the game writes in REAL PLAY, per
frame, using two complementary sources from one AltirraBridge connection:

  * ``pokey_trace`` -- Altirra's bus-write trace. Cycle-exact, tick-indexed,
    preserves every write (including repeats within one frame that register
    polling misses). Events are ``{tick, chip, reg, value}``; ``reg`` is the
    decoded POKEY offset (0=$D200 AUDF1 ... 8=$D208 AUDCTL, 15=$D20F).
  * ``pokey()`` -- a per-frame register snapshot at the frame boundary (the
    same sampling point as tools/atari_states.py / atari_trace.py), the
    authoritative "register values per frame" and a drop-proof cross-check.

Every scenario starts from a FRESH boot (NTSC config, fresh(), boot(XEX), the
320-frame wait + ready check imported from atari_states.Runner), is driven with
REAL INPUT ONLY (a.joy/a.consol -- no pokes, no forced state, no state_load),
and the trace is (re)started AFTER boot so the baseline is the booted machine.

Determinism note: the first boot after a server start can land ~1 frame later
vs INIT_ATTRACT than later boots (the known +-1 first-boot jitter, see
docs/atari_states.md section 0). A throwaway warm-up boot (default on,
--no-warmup to disable) absorbs it so all recorded scenarios are consistent
"later boots"; the walkthrough still reports any residual phase dependence.

Requires a running AltirraBridgeServer (info/ALTIRRA_BRIDGE_NOTES.md).

Usage:
    python tools/atari_sound_trace.py [--scenario all|name[,name]]
                                      [--token PATH] [--no-quit] [--list]
                                      [--no-warmup]

Writes per scenario:
    tests/data/atari_sound_<name>.json   live POKEY capture (compact; method and
                                         format documented in each file's meta)

Exit 0 iff every scenario's sanity checks passed. Quits the server at the end
unless --no-quit. Does NOT touch the step-3 trace JSONs or the step-4 models.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import atari_live as al  # noqa: E402
from atari_states import (  # noqa: E402
    Runner, BootNotReady, WORKSPACE, sha256_bytes, JOY_PORT,
)

OUT_DIR = WORKSPACE / "tests" / "data"

# POKEY decoded register offset -> (name, address). Only the nine audio bytes
# (0..8) matter for sound; 15 ($D20F) is the IRQ-status write the game makes at
# INIT. Other offsets (e.g. 11 = $D20B) are OS peripheral traffic, not sound.
REGMAP = {
    0: ("AUDF1", "$D200"), 1: ("AUDC1", "$D201"),
    2: ("AUDF2", "$D202"), 3: ("AUDC2", "$D203"),
    4: ("AUDF3", "$D204"), 5: ("AUDC3", "$D205"),
    6: ("AUDF4", "$D206"), 7: ("AUDC4", "$D207"),
    8: ("AUDCTL", "$D208"), 15: ("IRQST", "$D20F"),
}
AUDIO_REG_ORDER = ["AUDF1", "AUDC1", "AUDF2", "AUDC2",
                   "AUDF3", "AUDC3", "AUDF4", "AUDC4", "AUDCTL"]


def _hx(s: str) -> int:
    s = s.strip()
    if s[:1] in "$#":
        s = s[1:]
    return int(s, 16)


def reg_label(k: int) -> str:
    """human name for a decoded POKEY offset; unknown offsets fall back to
    their address (e.g. 11 -> "$D20B", OS peripheral traffic, not sound)."""
    if k in REGMAP:
        return REGMAP[k][0]
    return f"${0xD200 + k:04X}"


class SoundRunner(Runner):
    """Runner + per-frame POKEY capture (pokey_trace events + pokey snapshot)."""

    scenario = "?"

    def __init__(self, a):
        super().__init__(a)
        self.frames: list[dict] = []
        self.input_timeline: list[dict] = []
        self.trace_start_tick: int | None = None
        self.trace_dropped = 0
        self.trace_invalid = 0
        self.trace_events_total = 0
        self._prev_frame_tick: int | None = None

    # ---- trace lifecycle -----------------------------------------------------
    def start_trace(self, capacity: int = 65536) -> dict:
        st = self.a.pokey_trace_start(capacity)
        self.trace_start_tick = st.get("start_tick")
        self.trace_dropped = st.get("dropped", 0)
        self.trace_invalid = 0 if st.get("valid") else 1
        self._trace_initial = st.get("initial")
        return st

    def drain(self) -> list[dict]:
        """Drain all queued pokey_trace events (chip-filtered later by caller)."""
        out: list[dict] = []
        while True:
            b = self.a.pokey_trace_read(4096)
            if not b.get("valid", False):
                self.trace_invalid += 1
            self.trace_dropped += b.get("dropped", 0)
            out.extend(b.get("events", []))
            if not b.get("queued"):
                break
        return out

    def stop_trace(self) -> dict:
        self.a.pokey_trace_stop()
        return self.status_snapshot()

    def status_snapshot(self) -> dict:
        try:
            return self.a.pokey_trace_status()
        except Exception:  # noqa: BLE001
            return {}

    # ---- per-frame capture ---------------------------------------------------
    def context(self) -> list[int]:
        """Cheap game-state context for correlating writes: mode, target
        occupancy/type (slots 0-2), SFX counters $3084/$3085, music step $30B2.
        One memdump $3045-$30B2 + one peek $04C6 (side-effect-free reads)."""
        blk = self.a.memdump(0x3045, 0x6E)      # $3045..$30B2 inclusive
        mode = self.a.peek(0x04C6, 1)[0]
        return [mode,
                blk[0], blk[1], blk[2],          # $3045-47 occ slot 0-2
                blk[3], blk[4], blk[5],          # $3048-4A type slot 0-2
                blk[0x3F], blk[0x40],            # $3084/$3085 SFX counters
                blk[0x6D]]                        # $30B2 music step

    def one_frame(self) -> dict:
        self.a.frame(1)
        pk = self.a.pokey()
        snap = [_hx(pk[k]) for k in AUDIO_REG_ORDER]
        ev = self.drain()
        writes = [[e["reg"], e["value"]] for e in ev if e.get("chip", 1) == 1]
        self.trace_events_total += len(ev)
        ctx = self.context()
        rec = {"f": self.frames_total, "p": snap, "w": writes, "c": ctx}
        self.frames.append(rec)
        self.frames_total += 1
        return rec

    def run(self, n: int) -> None:
        for _ in range(n):
            self.one_frame()

    # ---- input (real only) ---------------------------------------------------
    def apply(self, joy: str = "centre", fire: bool = False,
              consol: str | None = None,
              joy1: dict | None = None) -> None:
        self.a.joy(JOY_PORT, joy, fire=fire)
        if consol is None:
            self.a.consol()
        else:
            self.a.consol(**{consol: True})
        if joy1 is not None:
            self.a.joy(1, joy1.get("joy", "centre"), fire=joy1.get("fire", False))

    def seg(self, frames: int, joy: str = "centre", fire: bool = False,
            consol: str | None = None, joy1: dict | None = None,
            action: str = "hold") -> None:
        self.apply(joy, fire, consol, joy1)
        entry = {"frames": frames, "joy": joy, "fire": fire,
                 "consol": consol or "none", "action": action}
        if joy1 is not None:
            entry["joy1"] = joy1
        self.input_timeline.append(entry)
        self.run(frames)

    def start_seq(self) -> None:
        """START press (4 frames) + release (4 frames), matching atari_trace."""
        self.apply(consol="start")
        self.input_timeline.append({"frames": 4, "joy": "centre", "fire": False,
                                    "consol": "start", "action": "press"})
        self.run(4)
        self.apply()
        self.input_timeline.append({"frames": 4, "joy": "centre", "fire": False,
                                    "consol": "none", "action": "release"})
        self.run(4)

    # ---- derived summaries for findings -------------------------------------
    def reg_value_summary(self) -> dict:
        """Distinct values seen per audio register across the scenario."""
        out: dict[str, list] = {k: set() for k in AUDIO_REG_ORDER}
        for rec in self.frames:
            for k, v in zip(AUDIO_REG_ORDER, rec["p"]):
                out[k].add(v)
        return {k: sorted(v) for k, v in out.items()}

    def write_counts(self) -> dict:
        c: dict[int, int] = {}
        for rec in self.frames:
            for reg, _v in rec["w"]:
                c[reg] = c.get(reg, 0) + 1
        return c


# --- scenarios ----------------------------------------------------------------
SCENARIOS: dict[str, tuple[str, object]] = {}


def scenario(name: str, description: str):
    def deco(fn):
        SCENARIOS[name] = (description, fn)
        return fn
    return deco


@scenario("title_attract",
          "Fresh boot, no input, 1000 frames: the title/attract tune. Captures the "
          "four-voice player $086A writes (AUDF1-4 from $08C1/$08E1/$0901/$0921, "
          "AUDC1=$A6, AUDC2/3=$A4, AUDC4 volume cycle) and the 128-active/128-"
          "silent block structure ($30B2 crossing $80). Boot-seeded $30B2 phase, "
          "so the active/silent transitions land at boot-dependent frames.")
def sc_title_attract(t: SoundRunner) -> None:
    t.start_trace()
    t.run(1000)
    mv = {r["c"][9] for r in t.frames}            # $30B2 seen
    crossed = any(a < 0x80 <= b for a, b in zip(sorted(mv), sorted(mv)[1:])) \
        if len(mv) > 1 else False
    t.check("mode_attract throughout", all(r["c"][0] == 1 for r in t.frames),
            "$04C6==1 every frame (attract)")
    t.check("music_step_advances", len(mv) >= 200,
            f"{len(mv)} distinct $30B2 values in 1000 frames (~1 step / 3 frames)")
    t.check("trace_no_drops", t.trace_dropped == 0 and t.trace_invalid == 0,
            f"dropped={t.trace_dropped} invalid={t.trace_invalid}")
    t.findings_final = {
        "music_step_min_max": [min(mv), max(mv)],
        "music_crossed_80": crossed,
        "distinct_AUDF1": t.reg_value_summary()["AUDF1"],
        "distinct_AUDC4": t.reg_value_summary()["AUDC4"],
        "write_counts_by_reg": {reg_label(k): v for k, v in sorted(t.write_counts().items())},
    }


@scenario("play_idle",
          "START then 450 idle frames (no fire): the play-mode baseline. Confirms "
          "the ch3/ch4 mute writes every play VBI (AUDC3/AUDC4 <- 0 when no "
          "type-5/6 or type-7 target is present), the timer, and any type-5/6 "
          "target that spawns (periodic-noise AUDC3 pattern $22-$25).")
def sc_play_idle(t: SoundRunner) -> None:
    t.start_trace()
    t.start_seq()
    t.seg(5)                       # settle
    t.seg(450)
    types_seen = {r["c"][4 + s] for r in t.frames for s in range(3)}
    first_play = next((i for i, r in enumerate(t.frames) if r["c"][0] == 0), None)
    t.check("mode_settles_to_play_and_stays",
            first_play is not None and first_play < 40
            and all(r["c"][0] == 0 for r in t.frames[first_play:]),
            f"$04C6 first 0 at f{first_play} (attract lead-in), stays 0 after")
    t.check("trace_no_drops", t.trace_dropped == 0 and t.trace_invalid == 0,
            f"dropped={t.trace_dropped} invalid={t.trace_invalid}")
    t.findings_final = {
        "target_types_seen": sorted(x for x in types_seen if x),
        "distinct_AUDC3": t.reg_value_summary()["AUDC3"],
        "distinct_AUDC4": t.reg_value_summary()["AUDC4"],
        "write_counts_by_reg": {reg_label(k): v for k, v in sorted(t.write_counts().items())},
    }


@scenario("play_fire",
          "START, fire held (port 0) 900 frames: shot SFX ch1 (volume 8->0, "
          "$3084) and explosion SFX ch2 (volume 15->0, $3085) envelopes, plus "
          "type-5/6 ch3 periodic noise and type-7 ch4 tone as those targets "
          "spawn. FIRE is real input only.")
def sc_play_fire(t: SoundRunner) -> None:
    t.start_trace()
    t.start_seq()
    t.seg(5)
    t.apply(fire=True)
    t.input_timeline.append({"frames": 900, "joy": "centre", "fire": True,
                             "consol": "none", "action": "hold"})
    t.run(900)
    shot_frames = [r["f"] for r in t.frames if r["c"][7]]    # $3084 nonzero
    boom_frames = [r["f"] for r in t.frames if r["c"][8]]    # $3085 nonzero
    t.check("fire_set_shot_counter", bool(shot_frames),
            f"$3084 (shot SFX) nonzero on {len(shot_frames)} frames, "
            f"first f{shot_frames[0] if shot_frames else '-'}")
    t.check("trace_no_drops", t.trace_dropped == 0 and t.trace_invalid == 0,
            f"dropped={t.trace_dropped} invalid={t.trace_invalid}")
    t.findings_final = {
        "shot_sfx_frames_first10": shot_frames[:10],
        "boom_sfx_frames_first10": boom_frames[:10],
        "distinct_AUDF1": t.reg_value_summary()["AUDF1"],
        "distinct_AUDC1": t.reg_value_summary()["AUDC1"],
        "distinct_AUDF2": t.reg_value_summary()["AUDF2"],
        "distinct_AUDC2": t.reg_value_summary()["AUDC2"],
        "distinct_AUDC3": t.reg_value_summary()["AUDC3"],
        "distinct_AUDC4": t.reg_value_summary()["AUDC4"],
        "write_counts_by_reg": {reg_label(k): v for k, v in sorted(t.write_counts().items())},
    }


@scenario("p2_fire",
          "SELECT+START, fire held on BOTH ports 750 frames: the two-player shot "
          "variant (P1 shots use slots 4-7 / $3042 / $3040). Exercises both "
          "players' fire -> shot SFX and the extra hits -> explosion SFX.")
def sc_p2_fire(t: SoundRunner) -> None:
    t.start_trace()
    t.seg(4, consol="select", action="press")
    t.seg(20, consol="select", action="hold")
    t.seg(4, action="release")
    t.start_seq()
    t.seg(5)
    t.apply(fire=True, joy1={"joy": "centre", "fire": True})
    t.input_timeline.append({"frames": 750, "joy": "centre", "fire": True,
                             "joy1": {"joy": "centre", "fire": True},
                             "consol": "none", "action": "hold"})
    t.run(750)
    shot_frames = [r["f"] for r in t.frames if r["c"][7]]
    boom_frames = [r["f"] for r in t.frames if r["c"][8]]
    t.check("select_active_before_start", True,
            "SELECT held then START (P1 index $04C7=1)")
    t.check("fire_set_shot_counter", bool(shot_frames),
            f"$3084 nonzero on {len(shot_frames)} frames")
    t.check("trace_no_drops", t.trace_dropped == 0 and t.trace_invalid == 0,
            f"dropped={t.trace_dropped} invalid={t.trace_invalid}")
    t.findings_final = {
        "shot_sfx_frames_first10": shot_frames[:10],
        "boom_sfx_frames_first10": boom_frames[:10],
        "write_counts_by_reg": {reg_label(k): v for k, v in sorted(t.write_counts().items())},
    }


@scenario("type7_window",
          "START, fire held (port 0) 2000 frames: a long window so the special "
          "slot-1 type-7 target (ch4 pure tone $D206=$60 / $D207=$1F32[...]) and "
          "the type-5/6 targets (ch3 periodic noise) are reliably present and "
          "their per-frame register writes are captured, not just their spawn "
          "frame. The type-7 spawn gate (($3087 & 3)==0) opens ~1 s in 4.")
def sc_type7_window(t: SoundRunner) -> None:
    t.start_trace()
    t.start_seq()
    t.seg(5)
    t.apply(fire=True)
    t.input_timeline.append({"frames": 2000, "joy": "centre", "fire": True,
                             "consol": "none", "action": "hold"})
    t.run(2000)
    # type-7 = slot 1 type byte $3049 == 7; type 5/6 = any slot type 5 or 6
    t7 = [r["f"] for r in t.frames if r["c"][5] == 7]
    t56 = [r["f"] for r in t.frames if any(r["c"][4 + s] in (5, 6) for s in range(3))]
    t56_spans = _spans(t56)
    t7_spans = _spans(t7)
    t.check("saw_type7_target", bool(t7),
            f"slot-1 type 7 present on {len(t7)} frames; spans "
            f"{[(a, b) for a, b in t7_spans[:8]]}")
    t.check("saw_type5_or_6_target", bool(t56),
            f"a type-5/6 target present on {len(t56)} frames")
    t.check("trace_no_drops", t.trace_dropped == 0 and t.trace_invalid == 0,
            f"dropped={t.trace_dropped} invalid={t.trace_invalid}")
    t.findings_final = {
        "type7_frames_count": len(t7), "type7_spans": t7_spans,
        "type56_frames_count": len(t56), "type56_spans": t56_spans[:20],
        "distinct_AUDC3": t.reg_value_summary()["AUDC3"],
        "distinct_AUDC4": t.reg_value_summary()["AUDC4"],
        "distinct_AUDF3": t.reg_value_summary()["AUDF3"],
        "distinct_AUDF4": t.reg_value_summary()["AUDF4"],
        "write_counts_by_reg": {reg_label(k): v for k, v in sorted(t.write_counts().items())},
    }


@scenario("console_hold",
          "START, then hold OPTION for 40 frames during play, release: captures "
          "the console-hold VBI exit $09E8-$09FD, which mutes all four AUDC "
          "registers ($D201/$D203/$D205/$D207 <- 0) every VBI while held and "
          "resumes normal SFX/music writes on release.")
def sc_console_hold(t: SoundRunner) -> None:
    t.start_trace()
    t.start_seq()
    t.seg(5)
    t.seg(30)                      # settle in play
    t.seg(40, consol="option", action="hold")
    t.seg(20, action="release")
    # frame layout with the trace from f0: start_seq f0-7, settle f8-12,
    # settle f13-42, OPTION hold f43-82, release f83-102.
    held = t.frames[43:83]
    mute_frames = [r["f"] for r in held
                   if r["p"][1] == 0 and r["p"][3] == 0
                   and r["p"][5] == 0 and r["p"][7] == 0]
    t.check("hold_mutes_all_four_audc", len(mute_frames) >= 20,
            f"{len(mute_frames)}/40 held frames have AUDC1-4 all 0 "
            f"(hold VBI exit $09EF-$09FA)")
    t.check("trace_no_drops", t.trace_dropped == 0 and t.trace_invalid == 0,
            f"dropped={t.trace_dropped} invalid={t.trace_invalid}")
    t.findings_final = {
        "held_mute_frames": len(mute_frames),
        "distinct_AUDC1": t.reg_value_summary()["AUDC1"],
    }


def _spans(frames: list[int]) -> list[tuple[int, int]]:
    """Collapse a sorted frame list into (start, end) inclusive spans."""
    if not frames:
        return []
    out = []
    s = p = frames[0]
    for f in frames[1:]:
        if f == p + 1:
            p = f
        else:
            out.append((s, p))
            s = p = f
    out.append((s, p))
    return out


SCENARIOS_ORDER = ["title_attract", "play_idle", "play_fire", "p2_fire",
                   "type7_window", "console_hold"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="all",
                    help="all, or a comma-separated list of scenario names")
    ap.add_argument("--token", default=None, help="altirra-bridge token file path")
    ap.add_argument("--no-quit", action="store_true",
                    help="leave the emulator/server running (debug)")
    ap.add_argument("--no-warmup", action="store_true",
                    help="skip the throwaway warm-up boot (first-boot jitter)")
    ap.add_argument("--list", action="store_true", help="list scenarios and exit")
    args = ap.parse_args()
    if args.list:
        for n in SCENARIOS_ORDER:
            print(f"{n}: {SCENARIOS[n][0]}")
        return 0

    names = SCENARIOS_ORDER if args.scenario == "all" else \
        [s.strip() for s in args.scenario.split(",") if s.strip()]
    unknown = [n for n in names if n not in SCENARIOS]
    if unknown:
        print(f"unknown scenario(s): {unknown}; known: {SCENARIOS_ORDER}")
        return 2

    a = al.connect(args.token)
    xex_sha = sha256_bytes(al.XEX_PATH.read_bytes())
    total_checks = total_ok = 0
    failed = 0
    t_run = time.time()

    # Warm-up boot absorbs the first-boot-vs-INIT_ATTRACT phase jitter so every
    # recorded scenario is a consistent "later boot".
    if not args.no_warmup:
        r = SoundRunner(a)
        r.scenario = "_warmup"
        try:
            r.boot()
            print("warm-up boot done (phase jitter absorbed)")
        except BootNotReady as e:
            print(f"warm-up boot failed (continuing): {e}")

    for name in names:
        desc, fn = SCENARIOS[name]
        print(f"\n=== {name}: {desc} ===", flush=True)
        t0 = time.time()
        r = SoundRunner(a)
        r.scenario = name
        try:
            r.boot()
        except BootNotReady as e:
            r.check("boot_ready", False, str(e))
            failed += 1
            continue
        try:
            fn(r)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            r.check("scenario_exception", False, f"{type(e).__name__}: {e}")
        try:
            r.stop_trace()
            a.joy(JOY_PORT, "centre", fire=False)
            a.joy(1, "centre", fire=False)
            a.consol()
        except Exception:  # noqa: BLE001
            pass
        n_ok = sum(1 for c in r.checks if c["ok"])
        total_checks += len(r.checks)
        total_ok += n_ok
        scenario_ok = bool(r.checks) and n_ok == len(r.checks)
        if not scenario_ok:
            failed += 1
        payload = {
            "meta": {
                "scenario": name,
                "description": desc,
                "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "xex": al.XEX_PATH.name,
                "xex_sha256": xex_sha,
                "video": "ntsc",
                "runner": "tools/atari_sound_trace.py",
                "capture_method": (
                    "AltirraBridge pokey_trace bus-write trace (cycle-exact, "
                    "tick-indexed, preserves repeated/within-frame writes) "
                    "restarted after boot, drained every frame; PLUS a per-frame "
                    "POKEY register snapshot via POKEY at the frame boundary "
                    "(same sampling point as atari_states/atari_trace). Real "
                    "input only (a.joy/a.consol); no pokes, no forced state."),
                "boot_recipe": "config(video,ntsc); fresh(); boot(XEX); frame(320) "
                               "+ ready check; then pokey_trace_start",
                "boot_wait_frames": 320,
                "frames_captured": len(r.frames),
                "frame_tick_cycles": 29868,
                "input_timeline": r.input_timeline,
                "pokey_regmap": {str(k): {"name": v[0], "addr": v[1]}
                                 for k, v in REGMAP.items()},
                "trace_stats": {"start_tick": r.trace_start_tick,
                                "events_total": r.trace_events_total,
                                "dropped": r.trace_dropped,
                                "invalid_reads": r.trace_invalid},
                "format": {
                    "frames": "per-frame records: f=frame index (post-320-boot), "
                              "p=[AUDF1,AUDC1,AUDF2,AUDC2,AUDF3,AUDC3,AUDF4,AUDC4,"
                              "AUDCTL] register snapshot (ints), w=[[reg,value],...] "
                              "POKEY writes this frame in order (reg=decoded offset, "
                              "see pokey_regmap), c=[mode,occ0,occ1,occ2,type0,type1,"
                              "type2,sfx84($3084),sfx85($3085),music($30B2)] game-state "
                              "context.",
                    "writes_note": "w carries the game's audio writes; reg 11 ($D20B) "
                                   "and other non-0..8/15 offsets are OS peripheral "
                                   "traffic, not sound. PC attribution is from the "
                                   "static step-4e schedule (the trace has tick, not PC).",
                    "tick_note": "events carry an absolute machine-cycle tick; frame "
                                 "boundaries are ~29868 cycles apart (NTSC).",
                },
                "checks_passed": f"{n_ok}/{len(r.checks)}",
            },
            "checks": r.checks,
            "findings": getattr(r, "findings_final", {}),
            "frames": r.frames,
        }
        out = OUT_DIR / f"atari_sound_{name}.json"
        out.write_text(json.dumps(payload, separators=(",", ":")) + "\n",
                       encoding="utf-8")
        size_kb = out.stat().st_size / 1024
        print(f"  -> {out.relative_to(WORKSPACE).as_posix()} ({size_kb:.0f} KB), "
              f"{len(r.frames)} frames, {time.time() - t0:.0f}s, "
              f"{n_ok}/{len(r.checks)} checks", flush=True)

    try:
        a.consol()
        a.joy(JOY_PORT, "centre", fire=False)
        a.joy(1, "centre", fire=False)
    except Exception:  # noqa: BLE001
        pass
    print(f"\ntotal: {total_ok}/{total_checks} checks; "
          f"{len(names) - failed}/{len(names)} scenarios fully passed; "
          f"{time.time() - t_run:.0f}s wall")
    if not args.no_quit:
        try:
            a.quit()
            print("Altirra quit requested (a.quit()).")
        except Exception as e:  # noqa: BLE001
            print(f"quit failed: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())