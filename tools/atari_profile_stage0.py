#!/usr/bin/env python3
"""Stage 0 Atari profiling for Seawolf II.

Runs named scenarios against the original XEX in AltirraBridge (NTSC) and writes
one JSON per scenario to tests/data/atari_profile_<scenario>.json. Each JSON has
the Altirra instruction-profiler total, the frame-poll cost, derived game work
per frame, DLI handler counts and object-count/state observations from the same
frames.

Usage (AltirraBridgeServer must already be running):
    python tools/atari_profile_stage0.py --token <token-file> --scenario all
    python tools/atari_profile_stage0.py --scenario play_sweep --frames 600

Scenarios:
    title            no START, boot/attract (title music)
    play_idle        START, no input
    play_sweep       START, fire held, left/right sweep every 90 frames
    play_player1     SELECT then START, fire held, sweep
    bonus            START, forced qualifying score + timer=1 to reach the real
                     "NEXT BONUS TIME AT" branch (profiling only; score/timer
                     are poked, everything else is the game's own code)
    timer_expiry     START, timer forced to 1 with no score -> attract
    attract_return   the attract frames after the timer-expiry return
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import tempfile
import time
from pathlib import Path

SDK = Path(r"F:\Emu\Atari800\Altirra\AlitrraBridge\sdk\python")
if str(SDK) not in sys.path:
    sys.path.insert(0, str(SDK))
from altirra_bridge import AltirraBridge  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
XEX = ROOT / "xex" / "Seawolf II.xex"
DATA = ROOT / "tests" / "data"
SHOTS = ROOT / "shots" / "stage0"
POLL_ADDRS = ("078a", "078c")
# Title/attract foreground music routine $086A waits for the frame counter in
# $086E/$0870; like the play poll this is idle spin, not game work.
TITLE_WAIT_ADDRS = ("086e", "0870")
# Handler entry points of the 13-DLI chain. In play, 14a7 runs 4 times; in
# attract, 14c9 replaces one 14a7 because $153F branches to it. Including both
# gives 13 handler entries per frame in both modes.
DLI265 = ("13f0", "140c", "1428", "1453", "14a7", "153f", "14c9", "1573", "14eb", "1505", "1522")


def find_token() -> str:
    env = os.environ.get("ALTIRRA_TOKEN")
    if env:
        return env
    cands: list[str] = []
    tmp = Path(tempfile.gettempdir())
    cands += glob.glob(str(tmp / "altirra-bridge-*.token"))
    cands += glob.glob(str(tmp / "dsh-*" / "altirra-bridge-*.token"))
    if not cands:
        raise SystemExit("no AltirraBridge token found; pass --token")
    return max(cands, key=lambda p: os.stat(p).st_mtime)


def run(a, frames: int) -> None:
    if frames > 0:
        a.frame(frames)
        a.clock()


def press_consol(a, name: str, hold: int = 2, after: int = 6) -> None:
    a.consol(**{name: True})
    run(a, hold)
    a.consol()
    run(a, after)


def boot(a) -> None:
    a.config("video", "ntsc")
    a.fresh()
    a.boot(str(XEX))
    run(a, 320)


def read_state(a) -> dict:
    m = a.memdump(0x3000, 0xB3)
    z = a.memdump(0x04C0, 0x10)
    return {
        "mode": z[6],
        "last_player": z[7],
        "timer": m[0x87],
        "timer_frac": m[0x88],
        "scores": list(z[0:6]),
        "threshold_hi": m[0xAF],
        "threshold_lo": m[0xAE],
        "bonus_count": m[0xA6],
        "targets": list(m[0x45:0x48]),
        "shot_y": list(m[0x23:0x2B]),
        "shot_x": list(m[0x2B:0x33]),
        "hscrol": list(m[0x08:0x12]),
    }


def scenario_input(a, scenario: str, f: int, frames: int) -> None:
    """Drive the joystick/console for frame f of the profiled run."""
    if scenario == "play_idle":
        a.joy(0, "centre", fire=False)
    elif scenario in ("play_sweep", "play_player1"):
        # Fire is held (active low); directions alternate every 90 frames so the
        # run visits both edges and maximises moving rows/shot slots.
        d = "left" if (f // 90) % 2 == 0 else "right"
        a.joy(0, d, fire=True)
    elif scenario == "bonus":
        a.joy(0, "centre", fire=False)
    elif scenario in ("title", "timer_expiry", "attract_return"):
        a.joy(0, "centre", fire=False)


def prepare(a, scenario: str) -> dict:
    """Boot and reach the start of the measured run. Returns metadata."""
    boot(a)
    meta = {"scenario": scenario, "forced": []}
    if scenario in ("title",):
        return meta
    if scenario in ("play_idle", "play_sweep", "play_player1", "bonus", "timer_expiry", "attract_return"):
        press_consol(a, "start")
        run(a, 20)
    if scenario == "play_player1":
        # SELECT only toggles $04C7 while a round is in progress.
        press_consol(a, "select")
        run(a, 10)
        meta["select_pressed"] = True
    if scenario == "bonus":
        st = read_state(a)
        p = st["last_player"]
        # Player p score is high=$04C0+p, low=$04C2+p. Set BCD 99 so the
        # threshold check at timer expiry passes.
        a.poke(0x04C0 + p, 0x00)
        a.poke(0x04C2 + p, 0x99)
        a.poke(0x3087, 0x01)
        a.poke(0x3088, 0x3B)
        meta["forced"] = ["score=99", "timer=1"]
        meta["player_index"] = p
        run(a, 90)  # let the real expiry/bonus code run before profiling
    if scenario == "timer_expiry":
        a.poke(0x3087, 0x01)
        a.poke(0x3088, 0x3B)
        meta["forced"] = ["timer=1", "no score"]
        run(a, 75)  # expiry has happened; now profiled run is attract
    if scenario == "attract_return":
        a.poke(0x3087, 0x01)
        a.poke(0x3088, 0x3B)
        run(a, 75)
        meta["forced"] = ["timer=1", "no score"]
    meta["start_state"] = read_state(a)
    return meta


def profile_scenario(a, scenario: str, frames: int, take_shots: bool) -> dict:
    meta = prepare(a, scenario)
    t0 = time.time()
    a.profile_start(mode="insns")
    stats = {"max_targets": 0, "max_shots": 0, "max_total_objects": 0, "frames_with_3_targets": 0,
             "frames_with_4_shots": 0, "mode_changes": 0, "timer_changes": 0, "score_changes": 0,
             "modes": {}, "first": None, "last": None}
    prev = None
    for f in range(frames):
        scenario_input(a, scenario, f, frames)
        run(a, 1)
        st = read_state(a)
        # Last frame of the run is not necessarily the one we want for shots;
        # take the shot at the end separately below.
        nt = sum(1 for x in st["targets"] if x)
        ns = sum(1 for x in st["shot_y"] if x)
        stats["max_targets"] = max(stats["max_targets"], nt)
        stats["max_shots"] = max(stats["max_shots"], ns)
        stats["max_total_objects"] = max(stats["max_total_objects"], nt + ns)
        stats["frames_with_3_targets"] += int(nt == 3)
        stats["frames_with_4_shots"] += int(ns == 4)
        stats["modes"][str(st["mode"])] = stats["modes"].get(str(st["mode"]), 0) + 1
        if prev is not None:
            stats["mode_changes"] += int(st["mode"] != prev["mode"])
            stats["timer_changes"] += int(st["timer"] != prev["timer"])
            stats["score_changes"] += int(st["scores"] != prev["scores"])
        if stats["first"] is None:
            stats["first"] = st
        stats["last"] = st
        prev = st
    a.profile_stop()
    prof = a.profile_dump(top=5000)
    hot_all = {h["addr"].lstrip("$").lower(): h for h in prof.get("hot", [])}
    total = prof.get("total_cycles", 0)
    poll = sum(hot_all.get(k, {}).get("cycles", 0) for k in POLL_ADDRS)
    music_wait = sum(hot_all.get(k, {}).get("cycles", 0) for k in TITLE_WAIT_ADDRS)
    dli = {k: hot_all.get(k, {}).get("insns", 0) for k in DLI265}
    dli_total = sum(dli.values())
    payload = {
        "scenario": scenario,
        "frames": frames,
        "elapsed_s": round(time.time() - t0, 2),
        "total_cycles": total,
        "total_insns": prof.get("total_insns"),
        "cycles_per_frame": total / frames if frames else None,
        "poll_cycles": poll,
        "poll_per_frame": poll / frames if frames else None,
        "game_cycles_per_frame": (total - poll) / frames if frames else None,
        "title_music_wait_cycles": music_wait,
        "title_music_wait_per_frame": music_wait / frames if frames else None,
        "work_cycles_per_frame": (total - poll - music_wait) / frames if frames else None,
        "dli_handler_insns": dli,
        "dli_per_frame": dli_total / frames if frames else None,
        "hot_top": prof.get("hot", [])[:120],
        "meta": meta,
        "stats": stats,
    }
    if take_shots:
        SHOTS.mkdir(parents=True, exist_ok=True)
        png = a.screenshot()
        (SHOTS / f"atari_{scenario}.png").write_bytes(png)
        payload["screenshot"] = f"shots/stage0/atari_{scenario}.png"
    return payload


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token")
    ap.add_argument("--scenario", default="all")
    ap.add_argument("--frames", type=int, default=600)
    ap.add_argument("--no-shots", action="store_true")
    args = ap.parse_args()
    scenarios = ["title", "play_idle", "play_sweep", "play_player1", "bonus", "timer_expiry", "attract_return"]
    if args.scenario != "all":
        scenarios = [s.strip() for s in args.scenario.split(",")]
    DATA.mkdir(parents=True, exist_ok=True)
    with AltirraBridge.from_token_file(args.token or find_token()) as a:
        for s in scenarios:
            data = profile_scenario(a, s, args.frames, not args.no_shots)
            out = DATA / f"atari_profile_{s}.json"
            out.write_text(json.dumps(data, indent=2), encoding="utf-8")
            print(f"{s}: {data['cycles_per_frame']:.0f} cyc/frame, poll {data['poll_per_frame']:.0f}, "
                  f"music-wait {data['title_music_wait_per_frame']:.0f}, work {data['work_cycles_per_frame']:.0f}, "
                  f"DLI {data['dli_per_frame']:.2f}/frame, max obj {data['stats']['max_total_objects']} -> {out}")
        a.joy(0, "centre", fire=False)
        a.consol()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
