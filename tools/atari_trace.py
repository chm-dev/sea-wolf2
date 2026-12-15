#!/usr/bin/env python3
"""Deterministic per-frame live-trace runner for Seawolf II (Stage 1 step 3).

Frame-indexed input timelines; every scenario starts from a FRESH boot exactly
like tools/atari_states.py (NTSC config, fresh(), boot(XEX), 320-frame wait
with the ready check) and is driven with real input only (a.joy/a.consol --
no pokes, no forced state, no state_load). The boot recipe is IMPORTED from
atari_states.Runner (not duplicated). If a state cannot be reached with real
input the scenario reports the live evidence and fails instead of faking it.

Requires an already-running AltirraBridgeServer (info/ALTIRRA_BRIDGE_NOTES.md).
Run on a FRESH server: the first boot after a server start lands 1 frame later
vs INIT_ATTRACT than later boots (docs/atari_states.md section 0).

Usage:
    python tools/atari_trace.py [--scenario all|name[,name]] [--token PATH]
                                [--no-quit] [--list]

Writes per scenario:
    tests/data/atari_trace_<name>.json        golden trace (compact diffs,
                                              format documented in each file's meta)
    shots/recon/atari_trace_<name>_<label>.png  screenshots (sha256 recorded)

Exit 0 iff every check passed. Quits the emulator at the end unless --no-quit.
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
    Runner, BootNotReady, WORKSPACE, sha256_bytes, screen_decode,
    HIT_VALUE_TABLE, bcd_add_byte_pair, bcd_pair,
)

OUT_DIR = WORKSPACE / "tests" / "data"
SHOTS_DIR = WORKSPACE / "shots" / "recon"

# --- captured regions (name, address, length) --------------------------------
# Per frame, every region is captured and stored as a diff against the
# previous frame (offset -> value); frame 0 stores the full contents.
REGIONS = [
    ("os",     0x04C0, 0x10),   # $04C0-$04CF scores/mode/player/best/timeout/level
    ("blk",    0x3000, 0xB3),   # $3000-$30B2 game block (scroltab, shots, boat,
                                #   targets, timers, latches $3095-$309C, ...)
    ("disp",   0x0500, 0x100),  # $0500-$05FF incl. DL copy window $051F-$0562
                                #   (LMS pointers of the 16 HSCROL rows live here)
    ("scr",    0x2500, 0xB00),  # $2500-$2FFF screen RAM (title buffers, rank row
                                #   $2EB8-$2EBF, HUD/message rows, target cells)
    ("dli",    0x15AC, 0x0C),   # $15AC-$15B7 palette source + VBI-mixed tables
                                #   ($15B2/$15B5 +Y written every VBI $0979-$0990)
    ("colt",   0x1F6A, 0x0C),   # $1F6A-$1F75 DLI colour source table
                                #   (COLPM0-3/PF0-2/BK sources read by the DLI chain)
    ("zp",     0x004E, 0x80),   # $004E-$00CD: palette masks $4E/$4F and the
                                #   title message/bonus pointers $CA-$CD (+ scratch)
    ("pmgmem", 0x3300, 0x500),  # PMG shape memory $3300-$37FF (the masks the
                                #   game itself builds per player/missile lane)
]
REGION_NAMES = [r[0] for r in REGIONS]
REGION_LEN = {nm: ln for nm, _a, ln in REGIONS}
REGION_ADDR = {nm: ad for nm, ad, _l in REGIONS}

# Derived sub-ranges inside the captured regions (see docs/atari_traces.md).
DL_ENTRY_ADDR = 0x051F           # SDLSTL; disp[0x1F:0x63]
HSCROL_ROWS = [0x0528, 0x052B, 0x052E, 0x0531, 0x0534, 0x0537, 0x053A,
               0x053D, 0x0540, 0x0543, 0x0546, 0x0549, 0x0550, 0x0553,
               0x0556, 0x0559]   # DL entries carrying the HSCROL bit (stage-0 list)
PAGEFLIP_STRIP = (0x3A, 0x4C)    # disp offsets $053A-$054B (patched from $2500)
RANK_ROW_SCR = (0x2EB8 - 0x2500, 8)  # scr -> rank render row $2EB8-$2EBF
# "RELOAD" ($1233 = " RELOAD     ") as screen codes (code = ascii - $20):
RELOAD_CODES = bytes(c - 0x20 for c in b"RELOAD")
RELOAD_ASCII = b"RELOAD"


def dl_lms(disp_bytes: list[int]) -> list[int]:
    """LMS pointers of the 16 HSCROL display-list rows (same list as
    tools/atari_raster_trace.py). Operand = 16-bit LE at entry+1/+2 inside the
    DL copy window; disp base is $0500, DL base $051F."""
    out = []
    for e in HSCROL_ROWS:
        off = e - 0x0500
        out.append(disp_bytes[off + 1] | (disp_bytes[off + 2] << 8))
    return out


def find_pattern(buf: bytes, pat: bytes) -> list[int]:
    return [i for i in range(len(buf) - len(pat) + 1) if buf[i:i + len(pat)] == pat]


def sanitize(d: dict) -> dict:
    return {k: v for k, v in d.items() if k != "ok"}


class TraceRunner(Runner):
    """Runner + per-frame capture of the REGIONS, event screenshots, hw samples."""

    scenario = "?"

    def __init__(self, a):
        super().__init__(a)
        self.frames_data: list[dict] = []
        self._prev: dict[str, list[int]] | None = None
        self.input_timeline: list[dict] = []
        self.hw_samples: list[dict] = []
        self._shot_labels: set[str] = set()
        self.findings: dict = {}
        self.rank_events: list[dict] = []
        self._prev_rank_row: bytes | None = None

    # ---- screenshots (trace-specific naming; never touches step-2 files) ----
    def tshot(self, label: str) -> str | None:
        if label in self._shot_labels:
            return None
        self._shot_labels.add(label)
        SHOTS_DIR.mkdir(parents=True, exist_ok=True)
        p = SHOTS_DIR / f"atari_trace_{self.scenario}_{label}.png"
        png = self.a.screenshot()
        p.write_bytes(png)
        sha = sha256_bytes(png)
        self.screenshots.append({"path": p.relative_to(WORKSPACE).as_posix(),
                                 "label": label, "sha256": sha,
                                 "frame": self.frames_total})
        return sha

    # ---- hardware samples (scenario boundary + event frames; NOT per frame) ----
    def hw_sample(self, note: str) -> dict:
        s = {"note": note, "frame": self.frames_total,
             "pmg": sanitize(self.a.pmg()),
             "pokey": sanitize(self.a.pokey()),
             "gtia": sanitize(self.a.gtia()),
             "antic": sanitize(self.a.antic())}
        self.hw_samples.append(s)
        return s

    # ---- capture / record ----
    def capture(self) -> dict[str, list[int]]:
        return {nm: list(self.a.memdump(addr, ln)) for nm, addr, ln in REGIONS}

    def _record(self, caps: dict[str, list[int]]) -> None:
        idx = self.frames_total
        if self._prev is None:
            rec = {"i": idx, "full": {nm: caps[nm] for nm in REGION_NAMES}}
        else:
            rec = {"i": idx}
            for nm in REGION_NAMES:
                cur, prev = caps[nm], self._prev[nm]
                d = {}
                for j in range(len(cur)):
                    if cur[j] != prev[j]:
                        d[str(j)] = cur[j]
                if d:
                    rec[nm] = d
        self.frames_data.append(rec)
        self._prev = caps

    def tick(self) -> dict[str, list[int]]:
        """Advance exactly one frame and record the capture (sampled after the
        frame gate, i.e. after that frame's deferred VBI ran)."""
        self.a.frame(1)
        caps = self.capture()
        self._record(caps)
        # rank-row watch ($2EB8-$2EBF): recorded for every scenario so the exact
        # re-point frame is present even across a console-key press sequence.
        row = bytes(caps["scr"][RANK_ROW_SCR[0]:RANK_ROW_SCR[0] + 8])
        if row != self._prev_rank_row:
            self.rank_events.append({"frame": self.frames_total,
                                     "old": (self._prev_rank_row.hex()
                                             if self._prev_rank_row else None),
                                     "new": row.hex()})
            self._prev_rank_row = row
        self.frames_total += 1
        return caps

    # ---- input ----
    def apply(self, joy: str = "centre", fire: bool = False,
              consol: str | None = None, joy1: dict | None = None) -> None:
        self.a.joy(0, joy, fire=fire)
        if consol is None:
            self.a.consol()
        else:
            self.a.consol(**{consol: True})
        if joy1 is not None:
            self.a.joy(1, joy1.get("joy", "centre"), fire=joy1.get("fire", False))

    def seg(self, frames: int, joy: str = "centre", fire: bool = False,
            consol: str | None = None, joy1: dict | None = None,
            action: str | None = None) -> None:
        """Apply an input state, run `frames` recorded frames, log the segment."""
        self.apply(joy, fire, consol, joy1)
        for _ in range(frames):
            self.tick()
        self.input_timeline.append({"frames": frames, "joy": joy, "fire": fire,
                                    "consol": consol or "none",
                                    "action": action or "hold",
                                    **({"joy1": joy1} if joy1 else {})})

    def key_press(self, key: str, var: int, expect: int,
                  hold: int = 4, hold_check: int = 20, after: int = 4) -> dict:
        """Console-key press with per-frame recording: hold `hold` frames (poll
        `var` for the press->effect latency), keep held `hold_check` more frames
        (prove a single toggle), release `after` frames. Returns the measurement."""
        before = self.rd8(var)
        self.apply("centre", False, key)
        latency = None
        val = before
        for f in range(1, hold + 1):
            self.tick()
            val = self.rd8(var)
            if latency is None and val != before:
                latency = f
        self.input_timeline.append({"frames": hold, "joy": "centre", "fire": False,
                                    "consol": key, "action": "press"})
        extra = 0
        for _ in range(hold_check):
            self.tick()
            v2 = self.rd8(var)
            if v2 != val:
                extra += 1
                val = v2
        self.input_timeline.append({"frames": hold_check, "joy": "centre",
                                    "fire": False, "consol": key, "action": "hold"})
        self.apply("centre", False, None)
        for _ in range(after):
            self.tick()
        self.input_timeline.append({"frames": after, "joy": "centre", "fire": False,
                                    "consol": "none", "action": "release"})
        ok = self.check(f"consol_{key}_toggles_{var:04X}",
                        val == expect and extra == 0 and latency is not None
                        and latency <= hold,
                        f"$04{var & 0xFF:02X} ${before:02X}->${val:02X} "
                        f"(expect ${expect:02X}), press->effect latency {latency} "
                        f"frames (hold {hold}); extra toggles while held: {extra} "
                        "(docs/atari_states.md section 0: 2-3 frames typical)")
        return {"before": before, "after": val,
                "extra_toggles_while_held": extra, "ok": ok}

    def start_seq(self) -> dict:
        """START press/release with per-frame recording; measures the $04C6 flip."""
        before = self.rd8(0x04C6)
        self.apply("centre", False, "start")
        latency = None
        for f in range(1, 5):
            self.tick()
            if latency is None and self.rd8(0x04C6) == 0:
                latency = f
        self.input_timeline.append({"frames": 4, "joy": "centre", "fire": False,
                                    "consol": "start", "action": "press"})
        self.apply("centre", False, None)
        for _ in range(4):
            self.tick()
        self.input_timeline.append({"frames": 4, "joy": "centre", "fire": False,
                                    "consol": "none", "action": "release"})
        ok = self.check("start_enters_game_04C6==0", self.rd8(0x04C6) == 0,
                        f"$04C6 ${before:02X}->${self.rd8(0x04C6):02X}, "
                        f"latency {latency} frames")
        return {"before": before, "latency_frames": latency, "ok": ok,
                "start_recorded_frame": 4 + (latency or 0)}

    # ---- history reconstruction (for checks/scans over past frames) ----
    def region_history(self, region: str) -> list[bytes]:
        """Rebuild every frame's region bytes (cumulative diffs)."""
        out: list[bytes] = []
        cur: list[int] | None = None
        ln = REGION_LEN[region]
        for rec in self.frames_data:
            if "full" in rec:
                cur = list(rec["full"][region])
            elif region in rec:
                assert cur is not None
                for k, v in rec[region].items():
                    cur[int(k)] = v
            out.append(bytes(cur) if cur else bytes(ln))
        return out


# --- scenarios ----------------------------------------------------------------
SCENARIOS: dict[str, tuple[str, object]] = {}


def scenario(name: str, description: str):
    def deco(fn):
        SCENARIOS[name] = (description, fn)
        return fn
    return deco


# ---------- title / attract ----------
@scenario("title_attract",
          "Fresh boot, no input, 400 recorded frames: attract animation, timeout "
          "countdown, DL page-flip patch, scroll phase $307B, $CA-$CD, music step.")
def sc_title_attract(t: TraceRunner) -> None:
    N = 400
    t.tshot("boot")
    mode_bad = []
    phase_vals: set[int] = set()
    ca_cd_vals: set[tuple] = set()
    music_vals: set[int] = set()
    sfx_bad = []
    timeout_first = timeout_last = None
    dl_patch_stable = True
    dl_patch_first = None
    scr_changes: list[tuple[int, int]] = []
    prev_scr = None
    prev_disp = None
    disp_change_frames = 0
    for _ in range(N):
        caps = t.tick()
        osb, blkb = caps["os"], caps["blk"]
        if osb[6] != 1:
            mode_bad.append(t.frames_total - 1)
        phase_vals.add(blkb[0x7B])
        ca_cd_vals.add((caps["zp"][0x7C], caps["zp"][0x7D],
                        caps["zp"][0x7E], caps["zp"][0x7F]))
        music_vals.add(blkb[0xB2])
        if blkb[0x84] or blkb[0x85]:
            sfx_bad.append((t.frames_total - 1, blkb[0x84], blkb[0x85]))
        tv = osb[0x0C] | (osb[0x0D] << 8)
        if timeout_first is None:
            timeout_first = tv
        timeout_last = tv
        patch = bytes(caps["disp"][PAGEFLIP_STRIP[0]:PAGEFLIP_STRIP[1]])
        if dl_patch_first is None:
            dl_patch_first = patch
        elif patch != dl_patch_first:
            dl_patch_stable = False
        if prev_scr is not None:
            diff = sum(1 for x, y in zip(caps["scr"], prev_scr) if x != y)
            if diff:
                scr_changes.append((t.frames_total - 1, diff))
            if caps["disp"] != prev_disp:
                disp_change_frames += 1
        prev_scr = caps["scr"]
        prev_disp = caps["disp"]
    t.check("attract_mode_stable_04C6==1", not mode_bad,
            f"$04C6==1 on all {N} frames" if not mode_bad
            else f"violations at {mode_bad[:5]}")
    delta = (timeout_first - timeout_last) & 0xFFFF
    t.check("attract_timeout_counting_down", 395 <= delta <= 405,
            f"$04CD:$04CC ${timeout_first >> 8:02X}${timeout_first & 0xFF:02X} -> "
            f"${timeout_last >> 8:02X}${timeout_last & 0xFF:02X} (dec by {delta} in "
            f"{N} frames; init $8F00, VBI dec $099D-$09AD)")
    t.check("scroll_phase_307B_static_in_attract", len(phase_vals) == 1,
            f"$307B values seen: {sorted(hex(v) for v in phase_vals)} "
            "(DEC site $0B58 is only reached with $04C6==0 -> static $9F in attract)")
    t.check("title_ptrs_CA_CD_static_in_attract", len(ca_cd_vals) == 1,
            f"$CA-$CD values seen: {[[hex(v) for v in s] for s in sorted(ca_cd_vals)]} "
            "(re-point site $0B62 needs $307B==$10 -> not reached in attract)")
    t.check("attract_sfx_counters_cleared_3084_3085", not sfx_bad,
            "$3084/$3085 == 0 on all frames (attract clear $079F/$07A2)"
            if not sfx_bad else f"non-zero at {sfx_bad[:5]}")
    t.check("music_step_30B2_advances", len(music_vals) >= 20,
            f"{len(music_vals)} distinct $30B2 values in {N} frames (TITLE_MUSIC $086A)")
    t.check("dl_pageflip_strip_stable", dl_patch_stable,
            "$053A-$054B (DL rows patched from $2500 each attract VBI, $09C6-$09D4) "
            "identical on all frames once established")
    big = [c for c in scr_changes if c[1] >= 192]
    t.check("no_page_level_screen_change_under_192_cells", not big,
            f"max screen-RAM change in one frame: "
            f"{max((c[1] for c in scr_changes), default=0)} cells "
            f"({len(scr_changes)} frames with any change; frames >=192: {big[:5]})")
    t.findings.update({
        "frames_with_screen_change": len(scr_changes),
        "max_screen_change_cells": max((c[1] for c in scr_changes), default=0),
        "frames_with_dl_change": disp_change_frames,
        "music_step_distinct_values": len(music_vals),
        "timeout_first_last": [timeout_first, timeout_last],
        "rank_row_events": t.rank_events,
    })
    t.hw_sample("after 320-frame boot wait + 400 attract frames")
    t.tshot("end")


@scenario("title_option",
          "Fresh boot; OPTION pressed at frame 60 ($04CE toggle), 400 frames total: "
          "rank-row/$CA-$CD/$307B response, double-buffer flags.")
def sc_title_option(t: TraceRunner) -> None:
    PRESS_AT = 60
    for _ in range(PRESS_AT):
        t.tick()
    t.input_timeline.append({"frames": PRESS_AT, "joy": "centre", "fire": False,
                             "consol": "none", "action": "lead-in (press at frame "
                             f"{PRESS_AT})"})
    t.tshot("pre_key")
    res = t.key_press("option", 0x04CE, expect=1)
    t.tshot("post_key")
    rem = 400 - t.frames_total
    rank_changes: list[tuple] = []
    rank_decode_series: list[tuple] = []
    row_active = 0
    inconsistent = []
    phase_vals: set[int] = set()
    ca_cd: set[tuple] = set()
    buf_flags_set = []
    prev_row = None
    prev_level = t.rd8(0x04CE)
    for _ in range(rem):
        caps = t.tick()
        f = t.frames_total - 1
        blkb = caps["blk"]
        phase_vals.add(blkb[0x7B])
        ca_cd.add((caps["zp"][0x7C], caps["zp"][0x7D], caps["zp"][0x7E],
                   caps["zp"][0x7F]))
        if blkb[0xB0] or blkb[0xB1]:
            buf_flags_set.append(f)
        row = bytes(caps["scr"][RANK_ROW_SCR[0]:RANK_ROW_SCR[0] + 8])
        dec = screen_decode(row)
        rank_decode_series.append((f, row.hex(), dec))
        if prev_row is not None and row != prev_row:
            rank_changes.append((f, prev_row.hex(), row.hex()))
        if dec in ("ADMIRAL ", "ENSIGN  "):
            row_active += 1
            expect = "ADMIRAL " if prev_level == 0 else "ENSIGN  "
            if dec != expect:
                inconsistent.append((f, dec, prev_level))
        prev_row = row
        prev_level = caps["os"][0x0E]
    t.check("rank_row_active_and_consistent",
            row_active >= 1 and not inconsistent,
            f"$2EB8-$2EBF decoded as a rank render on {row_active}/{rem} frames; "
            f"inconsistencies vs $04CE: {inconsistent[:5]}; changes at "
            f"{[(f, a, b) for f, a, b in rank_changes[:6]]}; see findings.rank_rows")
    t.check("scroll_phase_307B_static_after_option", len(phase_vals) == 1,
            f"$307B values after OPTION: {sorted(hex(v) for v in phase_vals)}")
    t.check("title_ptrs_CA_CD_static_after_option", len(ca_cd) == 1,
            f"$CA-$CD values after OPTION: {[[hex(v) for v in s] for s in sorted(ca_cd)]}")
    t.check("double_buffer_flags_never_set_in_attract", not buf_flags_set,
            f"$30B0/$30B1 set at {buf_flags_set[:5]}" if buf_flags_set
            else "$30B0/$30B1 stay 0 (set-sites $0BFD/$0B93 are play-mode only)")
    t.findings.update({
        "option_press": res,
        # Frame indices 0-based (lead fix: the in-loop `rank_changes` used
        # frames_total - 1, i.e. one less than the tick-indexed rank_events).
        "rank_row_change_frames": [[e["frame"], e["old"], e["new"]]
                                   for e in t.rank_events if e["old"] is not None],
        "rank_row_active_frames": row_active,
        "rank_rows_sampled": rank_decode_series[::40][:12],
        "rank_row_events": t.rank_events,
        "scroll_phase_values": sorted(phase_vals),
        "ca_cd_values": [[hex(v) for v in s] for s in sorted(ca_cd)],
    })


@scenario("title_select",
          "Fresh boot; SELECT pressed at frame 60 ($04C7 toggle), 400 frames: "
          "control comparison -- does SELECT change display list/rows vs OPTION?")
def sc_title_select(t: TraceRunner) -> None:
    PRESS_AT = 60
    for _ in range(PRESS_AT):
        t.tick()
    t.input_timeline.append({"frames": PRESS_AT, "joy": "centre", "fire": False,
                             "consol": "none", "action": "lead-in (press at frame "
                             f"{PRESS_AT})"})
    res = t.key_press("select", 0x04C7, expect=1)
    rem = 400 - t.frames_total
    phase_vals: set[int] = set()
    ca_cd: set[tuple] = set()
    dl_change_frames = 0
    prev_dl = None
    scr_changes: list[tuple[int, int]] = []
    prev_scr = None
    rank_active = 0
    for _ in range(rem):
        caps = t.tick()
        blkb = caps["blk"]
        phase_vals.add(blkb[0x7B])
        ca_cd.add((caps["zp"][0x7C], caps["zp"][0x7D], caps["zp"][0x7E],
                   caps["zp"][0x7F]))
        dl = bytes(caps["disp"])
        if prev_dl is not None and dl != prev_dl:
            dl_change_frames += 1
        prev_dl = dl
        if prev_scr is not None:
            d = sum(1 for x, y in zip(caps["scr"], prev_scr) if x != y)
            if d:
                scr_changes.append((t.frames_total - 1, d))
        prev_scr = caps["scr"]
        dec = screen_decode(bytes(caps["scr"][RANK_ROW_SCR[0]:RANK_ROW_SCR[0] + 8]))
        if dec in ("ADMIRAL ", "ENSIGN  "):
            rank_active += 1
    t.check("select_does_not_move_307B_or_CA_CD",
            len(phase_vals) == 1 and len(ca_cd) == 1,
            f"$307B {sorted(hex(v) for v in phase_vals)}, $CA-$CD "
            f"{[[hex(v) for v in s] for s in sorted(ca_cd)]}")
    t.check("rank_row_state_after_select_recorded", True,
            f"rank row decoded as a render on {rank_active}/{rem} frames "
            "(comparison data for the OPTION-vs-SELECT question)")
    t.findings.update({
        "select_press": res, "scroll_phase_values": sorted(phase_vals),
        "ca_cd_values": [[hex(v) for v in s] for s in sorted(ca_cd)],
        "frames_with_disp_change": dl_change_frames,
        "frames_with_scr_change": len(scr_changes),
        "max_scr_change": max((c[1] for c in scr_changes), default=0),
        "rank_row_events": t.rank_events,
    })
    t.tshot("post_key")


# ---------- basic play ----------
def _play_common_start(t: TraceRunner) -> None:
    t.start_seq()
    t.seg(5)  # settle


@scenario("play_idle",
          "START then 400 idle frames: timer, target spawns, boat drift, HSCROL "
          "counters (player rows vs target rows), display-list changes.")
def sc_play_idle(t: TraceRunner) -> None:
    _play_common_start(t)
    t.hw_sample("after START + settle")
    t.tshot("start")
    spawn_frames: dict[int, int] = {}
    boat_events: list[dict] = []
    prev_boat = None
    hscrol_change: dict[int, dict] = {}
    timer_frac_changes = 0
    prev_frac = None
    timeout_nonzero = 0
    scores_nonzero = 0
    dl_change_frames = 0
    prev_disp = None
    N = 400
    for _ in range(N):
        caps = t.tick()
        blkb, osb = caps["blk"], caps["os"]
        f = t.frames_total - 1
        if prev_frac is not None and blkb[0x88] != prev_frac:
            timer_frac_changes += 1
        prev_frac = blkb[0x88]
        if osb[0x0C] or osb[0x0D]:
            timeout_nonzero += 1
        if any(osb[0:6]):
            scores_nonzero += 1
        for s in range(3):
            if blkb[0x45 + s] and (0x45 + s) not in spawn_frames:
                spawn_frames[0x45 + s] = f
        boat = bytes(blkb[0x3B:0x3F])
        if prev_boat is not None and boat != prev_boat:
            boat_events.append({"frame": f, "x": list(boat)})
        prev_boat = boat
        for j in range(0x08, 0x16):
            v = blkb[j]
            if j not in hscrol_change:
                hscrol_change[j] = {"changes": 0, "last": v, "frames": []}
            if v != hscrol_change[j]["last"]:
                hscrol_change[j]["changes"] += 1
                hscrol_change[j]["last"] = v
                if len(hscrol_change[j]["frames"]) < 12:
                    hscrol_change[j]["frames"].append(f)
        if prev_disp is not None and caps["disp"] != prev_disp:
            dl_change_frames += 1
        prev_disp = caps["disp"]
    t.check("timer_ticks_in_game", timer_frac_changes >= 395,
            f"$3088 changed on {timer_frac_changes}/{N} frames; $3087=${caps['blk'][0x87]:02X} "
            f"at end; $3089=${caps['blk'][0x89]:02X}")
    t.check("attract_timeout_zeroed_in_game", timeout_nonzero == 0,
            f"$04CC/$04CD non-zero on {timeout_nonzero} frames")
    t.check("scores_zero_idle", scores_nonzero == 0,
            f"$04C0-$04C5 non-zero on {scores_nonzero} frames")
    t.check("targets_spawn_in_play", bool(spawn_frames),
            "first non-zero type byte per slot: "
            + str({hex(k): v for k, v in spawn_frames.items()}))
    t.check("boat_x_drifts", len(boat_events) >= 1,
            f"{len(boat_events)} drift events: "
            + "; ".join(f"f{e['frame']}:{[hex(v) for v in e['x']]}"
                        for e in boat_events))
    p0 = hscrol_change.get(0x0F, {"changes": 0})
    p1 = hscrol_change.get(0x10, {"changes": 0})
    t.check("player_row_counters_300F_3010_static_idle",
            p0["changes"] == 0 and p1["changes"] == 0,
            f"$300F changes={p0['changes']} $3010 changes={p1['changes']} "
            "(FEASIBILITY mapping [H]: player-0 row=$300F, player-1 row=$3010; "
            "idle => both static)")
    t.findings.update({
        "spawn_first_frames": {hex(k): v for k, v in spawn_frames.items()},
        "boat_drift_events": boat_events,
        "hscrol_counter_activity": {hex(k): v["changes"]
                                    for k, v in sorted(hscrol_change.items())
                                    if v["changes"]},
        "hscrol_detail": {hex(k): v for k, v in sorted(hscrol_change.items())
                          if v["changes"]},
        "timer_3087_3088_3089_end": [caps["blk"][0x87], caps["blk"][0x88],
                                     caps["blk"][0x89]],
        "frames_with_disp_change": dl_change_frames,
    })
    t.tshot("end")


@scenario("play_fire",
          "START, hold fire (port 0) 700 frames: shot slots $3023-$3032, reload "
          "lock $303F, hits/score/explosions, collision latch, RELOAD-label scan.")
def sc_play_fire(t: TraceRunner) -> None:
    _play_common_start(t)
    t.hw_sample("after START + settle, fire not yet held")
    N = 700
    t.apply("centre", True)  # fire held for the whole scenario
    shot_spawns: list[int] = []
    prev_life = [0] * 8
    ammo_seq: list[int] = []
    prev_ammo = t.rd8(0x3041)
    lock_frame = None
    score_events: list[dict] = []
    prev_score = t.dump(0x04C0, 6)
    shadow_events: list[dict] = []
    prev_shadow = t.dump(0x3095, 8)
    hits: list[dict] = []
    prev_tgt = t.dump(0x3045, 0x1E)
    pmg_changed_offsets: set[int] = set()
    prev_pmg = None
    dl_change_frames = 0
    prev_disp = None
    hscrol_frames_changed = 0
    prev_hscrol = None
    for _ in range(N):
        caps = t.tick()
        f = t.frames_total - 1
        blkb, osb = caps["blk"], caps["os"]
        life = blkb[0x23:0x2B]
        for s in range(8):
            if life[s] and not prev_life[s]:
                shot_spawns.append(f)
                if len(shot_spawns) == 1:
                    t.tshot("first_shot")
                    t.hw_sample("first_shot_spawn")
        prev_life = list(life)
        ammo = blkb[0x41]
        if ammo != prev_ammo:
            ammo_seq.append(ammo)
            prev_ammo = ammo
        if lock_frame is None and blkb[0x3F]:
            lock_frame = f
            t.tshot("reload_lock")
            t.hw_sample("reload_lock")
        score = list(osb[0:6])
        if score != prev_score:
            score_events.append({"frame": f, "old": prev_score, "new": score})
            prev_score = score
        shadow = list(blkb[0x95:0x9D])
        if shadow != prev_shadow:
            shadow_events.append({"frame": f, "delta":
                                  {hex(0x95 + j): [prev_shadow[j], shadow[j]]
                                   for j in range(8) if shadow[j] != prev_shadow[j]}})
            prev_shadow = shadow
        tgt = blkb[0x45:0x63]
        if tgt != prev_tgt:
            for s in range(3):
                old, new = prev_tgt[3 + s], tgt[3 + s]
                if old != 8 and new == 8:
                    hits.append({"hit_frame": f, "slot": s, "old_type": old})
                    # capture hardware (GTIA/PMG/POKEY/ANTIC readback) on the hit
                    # frame: the $3095+slot latch source question needs it.
                    t.hw_sample(f"hit_slot{s}_frame{f}")
            prev_tgt = list(tgt)
        for h in hits:
            s = h["slot"]
            v = blkb[0x48 + s]
            if v == 9 and "state09" not in h:
                h["state09"] = f
            if v == 0x0A and "state0A" not in h:
                h["state0A"] = f
            if "state0A" in h and v == 0 and "despawn" not in h:
                h["despawn"] = f
        if prev_pmg is not None:
            for j in range(len(caps["pmgmem"])):
                if caps["pmgmem"][j] != prev_pmg[j]:
                    pmg_changed_offsets.add(j)
                    if len(pmg_changed_offsets) > 4096:
                        break
        prev_pmg = caps["pmgmem"]
        if prev_disp is not None and caps["disp"] != prev_disp:
            dl_change_frames += 1
        prev_disp = caps["disp"]
        hs = bytes(blkb[0x08:0x16])
        if prev_hscrol is not None and hs != prev_hscrol:
            hscrol_frames_changed += 1
        prev_hscrol = hs
    t.apply("centre", False)
    # ---- RELOAD-label scans (open question: display path of the HUD label) ----
    first_shot = shot_spawns[0] if shot_spawns else None
    scan_frames = []
    if first_shot is not None and first_shot > 0:
        scan_frames.append(("pre_first_shot", first_shot - 1))
    if lock_frame is not None:
        scan_frames.append(("lock_frame", lock_frame))
        scan_frames.append(("lock_plus_40", min(lock_frame + 40, t.frames_total - 1)))
    scan_frames.append(("end", t.frames_total - 1))
    reload_scans = []
    for label, fr in scan_frames:
        if fr < 0 or fr >= len(t.frames_data):
            continue
        scr_hist = t.region_history("scr")
        disp_hist = t.region_history("disp")
        blk_hist = t.region_history("blk")
        reload_scans.append({
            "label": label, "frame": fr,
            "scr_hits": [{"addr": f"${0x2500 + o:04X}"}
                         for o in find_pattern(scr_hist[fr], RELOAD_CODES)],
            "disp_hits": [{"addr": f"${0x0500 + o:04X}"}
                          for o in find_pattern(disp_hist[fr], RELOAD_CODES)],
            "blk_hits": [{"addr": f"${0x3000 + o:04X}"}
                         for o in find_pattern(blk_hist[fr], RELOAD_CODES)],
            "ascii_scr": bool(find_pattern(scr_hist[fr], RELOAD_ASCII)),
        })
    # ---- checks ----
    t.check("fire_held_shots_spawn", len(shot_spawns) >= 4,
            f"{len(shot_spawns)} shot-spawn events in {N} fire-held frames: "
            f"{shot_spawns}")
    intervals = [b - a for a, b in zip(shot_spawns, shot_spawns[1:])][:6]
    t.check("first_magazine_interval_33",
            len(shot_spawns) >= 4 and all(x == 33 for x in intervals[:3]),
            f"first spawn intervals {intervals} "
            "(step 2: 33 frames = cooldown $20 + 1 check frame)")
    t.check("ammo_sequence_3041", ammo_seq[:4] == [0x03, 0x02, 0x01, 0x00],
            f"$3041 sequence {['$%02X' % v for v in ammo_seq[:8]]} "
            "(DEC & $3 wrap; step 2: 03,02,01,00)")
    t.check("reload_lock_98_set_on_wrap", lock_frame is not None,
            f"$303F=$98 first seen at frame {lock_frame}" if lock_frame is not None
            else "no $303F change in window")
    t.check("hits_observed", len(score_events) >= 1,
            f"{len(score_events)} score-change frames: "
            + ", ".join(f"f{e['frame']} " + "->".join(f"{b:02X}" for b in e["new"])
                        for e in score_events[:6]))
    # BCD score add vs the $11D5 table, hit-frame pairing
    ok_bcd, paired, bcd_detail = True, 0, []
    for e in score_events:
        h = next((h for h in hits if h["hit_frame"] == e["frame"]), None)
        if h is None or h["old_type"] is None or h["old_type"] >= len(HIT_VALUE_TABLE):
            continue
        paired += 1
        val = HIT_VALUE_TABLE[h["old_type"]]
        hi, lo, carry = bcd_add_byte_pair(e["old"][0], e["old"][2], val)
        ok = (e["new"][0] == hi and e["new"][2] == lo and carry == 0)
        ok_bcd = ok_bcd and ok
        bcd_detail.append(f"f{e['frame']}: type {h['old_type']:02X} -> table "
                          f"${val:02X}, $04C0/$04C2 {e['old'][0]:02X}/{e['old'][2]:02X}"
                          f" -> {e['new'][0]:02X}/{e['new'][2]:02X} "
                          f"(expect {hi:02X}/{lo:02X}) {'OK' if ok else 'MISMATCH'}")
    t.check("score_add_matches_value_table",
            ok_bcd and paired == len(score_events),
            "; ".join(bcd_detail[:4]) + f"; BCD-paired {paired}/{len(score_events)} "
            "score events (table $11D5-$11DC indexed by $3048+slot pre-hit, "
            "step-2 section 5.2)")
    # collision-latch one-shot on hit frames
    latch_detail, latch_ok = [], True
    for h in hits[:4]:
        ev = next((s for s in shadow_events if s["frame"] == h["hit_frame"]), None)
        if ev is None:
            latch_ok = False
            latch_detail.append(f"f{h['hit_frame']}: no shadow event")
            continue
        nz = [k for k, (a, b) in ev["delta"].items() if a == 0 and b != 0]
        ev2 = next((s for s in shadow_events if s["frame"] == h["hit_frame"] + 1), None)
        cleared = ev2 is not None and any(
            b == 0 for k, (a, b) in ev2["delta"].items() if k in nz)
        latch_ok = latch_ok and len(nz) == 1 and cleared
        latch_detail.append(f"f{h['hit_frame']}: nonzero->"
                            f"{ {k: ev['delta'][k][1] for k in nz} } "
                            f"cleared_next_frame={cleared}")
    t.check("collision_latch_one_shot_on_hit_frames", latch_ok and bool(hits),
            "; ".join(latch_detail) + " ($3095+slot one-shot, step-2 section 5.4)")
    prog = [h for h in hits if "state09" in h and "state0A" in h]
    t.check("explosion_progression_08_09_0A_despawn", bool(prog),
            "; ".join(f"hit f{h['hit_frame']} slot {h['slot']}: 09@{h.get('state09')} "
                      f"0A@{h.get('state0A')} despawn@{h.get('despawn')}"
                      for h in hits[:3]))
    t.check("reload_label_scan_recorded", len(reload_scans) >= 2,
            "; ".join(f"{s['label']}(f{s['frame']}): scr={len(s['scr_hits'])} "
                      f"disp={len(s['disp_hits'])} blk={len(s['blk_hits'])} "
                      f"ascii={s['ascii_scr']}" for s in reload_scans)
            + " -- 'RELOAD' screen codes ($1233 string) searched in $2500-$2FFF, "
              "$0500-$05FF, $3000-$30B2 at the listed frames; result in findings")
    t.findings.update({
        "shot_spawn_frames": shot_spawns,
        "ammo_seq_3041": ammo_seq,
        "reload_lock_frame": lock_frame,
        "score_events": score_events,
        "shadow_events": shadow_events,
        "hits": hits,
        "reload_scans": reload_scans,
        "pmgmem_changed_offsets_count": len(pmg_changed_offsets),
        "pmgmem_changed_offsets": sorted(pmg_changed_offsets)[:400],
        "frames_with_disp_change": dl_change_frames,
        "frames_with_hscrol_change": hscrol_frames_changed,
    })
    t.tshot("end")


@scenario("play_move",
          "START; left 100 / right 200 / centre 100 / left 80 / right 80 / centre "
          "40: player X $308D, clamps, which HSCROL counters + LMS rows move.")
def sc_play_move(t: TraceRunner) -> None:
    _play_common_start(t)
    base_x = t.rd8(0x308D)
    x_series: list[int] = []
    p1_seen: set[int] = set()
    seg_changes: dict[str, dict[int, int]] = {}
    prev_counters = None
    lms_change_frames = 0
    prev_lms = None
    boat_events: list[dict] = []
    prev_boat = None
    segments = [("left", 100, "left"), ("right", 200, "right"),
                ("centre", 100, "centre"), ("left2", 80, "left"),
                ("right2", 80, "right"), ("centre2", 40, "centre")]
    shot_after = {"left": "after_left", "right": "after_right"}
    for name, n, joy in segments:
        t.apply(joy)
        seg_changes[name] = {}
        for _ in range(n):
            caps = t.tick()
            blkb = caps["blk"]
            x_series.append(blkb[0x8D])
            p1_seen.add(blkb[0x8E])
            counters = blkb[0x08:0x16]
            if prev_counters is not None:
                for j in range(0x0E):
                    if counters[j] != prev_counters[j]:
                        addr = 0x3008 + j
                        seg_changes[name][addr] = seg_changes[name].get(addr, 0) + 1
            prev_counters = counters
            lms = dl_lms(caps["disp"])
            if prev_lms is not None and lms != prev_lms:
                lms_change_frames += 1
            prev_lms = lms
            boat = bytes(blkb[0x3B:0x3F])
            if prev_boat is not None and boat != prev_boat:
                boat_events.append({"frame": t.frames_total - 1, "x": list(boat)})
            prev_boat = boat
        t.input_timeline.append({"frames": n, "joy": joy, "fire": False,
                                 "consol": "none", "action": "hold"})
        if name in shot_after:
            t.tshot(shot_after[name])
    left1 = x_series[:100]
    right1 = x_series[100:300]
    min_left, max_right = min(left1), max(right1)
    mono_l = all(b - a in (0, -1) for a, b in zip(left1, left1[1:]))
    mono_r = all(b - a in (0, 1) for a, b in zip(right1, right1[1:]))
    latency = None
    for i, v in enumerate(x_series[:110]):
        if v != base_x:
            latency = i + 1  # frames after the input segment started
            break
    t.check("move_latency_1_to_2_frames", latency is not None and latency <= 2,
            f"$308D first changed {latency} frames after the left-hold started "
            f"(base ${base_x:02X}); step-2 constant: 1 frame")
    t.check("left_clamp_37_reached", min_left == 0x37,
            f"left hold: min ${min_left:02X} (${min_left}) within 100 frames; "
            f"monotonic non-increasing: {mono_l}")
    t.check("right_clamp_C8_reached", max_right == 0xC8,
            f"right hold: max ${max_right:02X} (${max_right}) within 200 frames; "
            f"monotonic non-decreasing: {mono_r}")
    t.check("final_x_C8_after_back_forth", x_series[-1] == 0xC8,
            f"end ${x_series[-1]:02X} (left 100 -> clamp $37, right 200 -> clamp "
            "$C8, centre, left 80 -> $78, right 80 -> $C8, centre)")
    t.check("player1_x_308E_static", p1_seen == {0xA0},
            f"$308E values seen: {sorted(hex(v) for v in p1_seen)} (port 0 only)")
    left_changes = seg_changes["left"]
    t.check("move_drives_hscrol_counters",
            bool(left_changes) and max(left_changes.values()) >= 30,
            f"counter changes during left-hold: "
            f"{ {hex(a): v for a, v in sorted(left_changes.items())} }; right-hold: "
            f"{ {hex(a): v for a, v in sorted(seg_changes['right'].items())} }")
    # discriminating counters: move during player motion, silent in the final
    # centre tail (targets keep scrolling, so target-row counters stay active)
    move_set = set(left_changes) | set(seg_changes["right"])
    tail = seg_changes["centre2"]
    discriminating = sorted(a for a in move_set if tail.get(a, 0) == 0)
    t.findings.update({
        "x_latency_frames": latency,
        "base_x": base_x,
        "counter_changes_per_segment": {
            k: {hex(a): v for a, v in sorted(vv.items())}
            for k, vv in seg_changes.items()},
        "counters_moving_with_player_not_targets": [hex(a) for a in discriminating],
        "lms_change_frames": lms_change_frames,
        "boat_drift_events": boat_events,
    })
    t.tshot("end")


@scenario("p2_fire",
          "SELECT+START, fire held on BOTH ports 600 frames: slot mapping (P1 -> "
          "slots 4-7, $3042/$3040), interleaved score bytes, second-player path.")
def sc_p2_fire(t: TraceRunner) -> None:
    t.seg(4, consol="select", action="press")
    t.seg(20, consol="select", action="hold")
    t.seg(4, action="release")
    st = t.start_seq()
    t.seg(5)
    t.check("select_active_before_start", t.rd8(0x04C7) == 1,
            f"$04C7=${t.rd8(0x04C7):02X} after SELECT 4/20/4")
    t.hw_sample("after SELECT+START+settle, fire not yet held")
    t.tshot("start")
    N = 600
    t.apply("centre", True, None, joy1={"joy": "centre", "fire": True})
    group_spawns: dict[str, list[int]] = {"p0_slots0_3": [], "p1_slots4_7": []}
    prev_life = [0] * 8
    ammo_seq = {1: [], 2: []}
    prev_ammo = (t.rd8(0x3041), t.rd8(0x3042))
    lock_seen = {0x303F: False, 0x3040: False}
    score_events: list[dict] = []
    prev_score = t.dump(0x04C0, 6)
    shadow_events: list[dict] = []
    prev_shadow = t.dump(0x3095, 8)
    p1x_seen: set[int] = set()
    for _ in range(N):
        caps = t.tick()
        f = t.frames_total - 1
        blkb, osb = caps["blk"], caps["os"]
        p1x_seen.add(blkb[0x8E])
        life = blkb[0x23:0x2B]
        for s in range(8):
            if life[s] and not prev_life[s]:
                grp = "p0_slots0_3" if s < 4 else "p1_slots4_7"
                group_spawns[grp].append(f)
        prev_life = list(life)
        a0, a1 = blkb[0x41], blkb[0x42]
        if a0 != prev_ammo[0]:
            ammo_seq[1].append(a0)
        if a1 != prev_ammo[1]:
            ammo_seq[2].append(a1)
        prev_ammo = (a0, a1)
        if blkb[0x3F]:
            lock_seen[0x303F] = True
        if blkb[0x40]:
            lock_seen[0x3040] = True
        score = list(osb[0:6])
        if score != prev_score:
            score_events.append({"frame": f, "old": prev_score, "new": score})
            prev_score = score
        shadow = list(blkb[0x95:0x9D])
        if shadow != prev_shadow:
            shadow_events.append({"frame": f, "delta":
                                  {hex(0x95 + j): [prev_shadow[j], shadow[j]]
                                   for j in range(8) if shadow[j] != prev_shadow[j]}})
            prev_shadow = shadow
    t.apply("centre", False, None, joy1={"joy": "centre", "fire": False})
    t.input_timeline.append({"frames": N, "joy": "centre", "fire": True,
                             "joy1": {"joy": "centre", "fire": True},
                             "consol": "none", "action": "hold"})
    t.check("mode_in_game", t.rd8(0x04C6) == 0, f"$04C6=${t.rd8(0x04C6):02X}")
    t.check("p0_shots_slots_0_3", len(group_spawns["p0_slots0_3"]) >= 1,
            f"slot 0-3 spawn frames: {group_spawns['p0_slots0_3'][:12]} "
            f"({len(group_spawns['p0_slots0_3'])} total)")
    t.check("p1_shots_slots_4_7", len(group_spawns["p1_slots4_7"]) >= 1,
            f"slot 4-7 spawn frames: {group_spawns['p1_slots4_7'][:12]} "
            f"({len(group_spawns['p1_slots4_7'])} total) -- player-1 shots use "
            "slot = $04C7*4 + ammo ($1F8F table), X shadow $302F-$3032, DLI "
            "band-4 copies them to HPOSP0-3 ($1462)")
    t.check("p1_ammo_3042_ticks", len(ammo_seq[2]) >= 1,
            f"$3042 (player-1 ammo) changes: {['$%02X' % v for v in ammo_seq[2][:8]]}; "
            f"$3041 (player-0): {['$%02X' % v for v in ammo_seq[1][:8]]}")
    t.check("both_reload_locks_observed", lock_seen[0x303F] and lock_seen[0x3040],
            f"$303F (P0 lock) seen={lock_seen[0x303F]}, $3040 (P1 lock) "
            f"seen={lock_seen[0x3040]} in {N} frames")
    t.check("score_events_observed", len(score_events) >= 1,
            f"{len(score_events)} score-change frames: "
            + ", ".join(f"f{e['frame']}" for e in score_events[:8])
            + " (interleaved BCD: P0 $04C0/$04C2/$04C4, P1 $04C1/$04C3/$04C5)")
    t.check("player1_x_308E_static", p1x_seen == {0xA0},
            f"$308E values seen: {sorted(hex(v) for v in p1x_seen)} "
            "(no port-1 stick movement)")
    t.findings.update({
        "group_spawns": group_spawns,
        "ammo_seq": {str(k): v for k, v in ammo_seq.items()},
        "reload_locks": {hex(k): v for k, v in lock_seen.items()},
        "score_events": score_events[:20], "shadow_events": shadow_events[:20],
    })
    t.tshot("end")


@scenario("attract_timeout",
          "Fresh boot, no input, 4400 frames: the $04CC/$04CD timeout reaches the "
          "restart window -> INIT_ATTRACT re-entry; best score/page behaviour.")
def sc_attract_timeout(t: TraceRunner) -> None:
    N = 4400
    t.tshot("boot")
    reinit_frame = None
    prev_tv = None
    best_first = best_last = None
    big_scr_frames: list[tuple[int, int]] = []
    prev_scr = None
    timer_vals: list[tuple[int, int]] = []
    mode_vals: set[int] = set()
    for _ in range(N):
        caps = t.tick()
        osb, blkb = caps["os"], caps["blk"]
        tv = osb[0x0C] | (osb[0x0D] << 8)
        mode_vals.add(osb[6])
        timer_vals.append((t.frames_total - 1, blkb[0x87]))
        if best_first is None:
            best_first = list(osb[8:11])
        best_last = list(osb[8:11])
        if reinit_frame is None and prev_tv is not None:
            if tv > prev_tv and osb[0x0D] == 0x8F:
                reinit_frame = t.frames_total - 1
                t.tshot("reinit")
        prev_tv = tv
        if prev_scr is not None:
            diff = sum(1 for x, y in zip(caps["scr"], prev_scr) if x != y)
            if diff >= 192:
                big_scr_frames.append((t.frames_total - 1, diff))
        prev_scr = caps["scr"]
    t.check("timeout_reinit_observed", reinit_frame is not None,
            (f"$04CD:$04CC jumped back to $8Fxx at frame {reinit_frame} "
             "(foreground restart window $07A8-$07B7: high byte $01-$7F -> "
             "JMP ($000A) -> INIT_ATTRACT)") if reinit_frame is not None
            else f"no re-init within {N} frames; last $04CD:$04CC="
                 f"${prev_tv >> 8:02X}${prev_tv & 0xFF:02X} -- NOT poked")
    t.check("best_score_unchanged", best_first == best_last == [0, 0, 0],
            f"$04C8-$04CA {best_first} -> {best_last} "
            "(INIT_ATTRACT does not clear the best score)")
    # On the re-init frame the sample can land between INIT_SHARED's $3000-page
    # clear ($064C) and the $3087=$99 re-arm ($076A), so $3087 may read $00 for
    # exactly the re-init frame -- allow that one frame, fail on anything else.
    bad_timer = [(f, v) for f, v in timer_vals
                 if v != 0x99 and not (v == 0 and f == reinit_frame)]
    t.check("timer_frozen_attract_3087_99", not bad_timer,
            f"$3087=$99 on all {N} frames" if not bad_timer else
            f"$3087 deviations: {bad_timer[:6]} (re-init frame {reinit_frame})")
    t.check("mode_stays_attract", mode_vals == {1},
            f"$04C6 values seen: {sorted(hex(v) for v in mode_vals)}")
    outside = [b for b in big_scr_frames
               if reinit_frame is None or abs(b[0] - reinit_frame) > 4]
    t.check("no_page_level_screen_change_except_reinit", not outside,
            f"frames with >=192 screen-RAM cells changed: {big_scr_frames[:8]}"
            + (f"; outside reinit +/-4: {outside[:8]}" if outside else ""))
    t.findings.update({
        "reinit_frame": reinit_frame,
        "best_first_last": [best_first, best_last],
        "big_scr_change_frames": big_scr_frames[:20],
        "frames_total": N,
    })
    t.tshot("end")


# ---------- second half: round end, bonus branch, high score ------------------
# Recipes and frame budgets come from docs/atari_states.md sections 6-7 (proven
# with real input there): the first natural expiry is ~5,931 frames after the
# START press/release + 5 settle frames, and the two-player recipe (SELECT on the
# title, then fire held on BOTH ports) takes the bonus branch at the first expiry
# and returns at the second (~+1,800 frames). Real input only, no pokes, no
# forced state, fresh boot per scenario -- same rules as the first half.

DECISION_MIN_FRAME = 5000          # the first expiry is ~5,931 frames in
MSG_ROW_OFF = 0x26C6 - 0x2500      # $26C6-$26DF: "NEXT BONUS TIME AT " + digits
MSG_ROW_LEN = 26
RANK_ROW_OFF = 0x2EB8 - 0x2500     # $2EB8-$2EBF rank render ($1009-$1021)
HIGH_ROW_OFF = 0x2ED6 - 0x2500     # $2ED6-$2EDD title HIGH SCORE digits
ADMIRAL_ROW = "ADMIRAL "


def _bcd_dec(v: int) -> int:
    """BCD byte -> decimal value (each nibble is a digit)."""
    return (v >> 4) * 10 + (v & 0x0F)


def _threshold_digits(lo: int, hi: int) -> str:
    """The 6 digits the bonus print ($1107-$1117 via $1260) emits for $30AE/$30AF."""
    return f"{hi >> 4}{hi & 0xF}{lo >> 4}{lo & 0xF}00"


@scenario("round_idle_expiry",
          "One-player idle round: START, no input until the natural timer expiry -> "
          "bonus-decision VBI -> return to attract, then 60 attract frames. "
          "Per-frame $3087/$3088/$3089, $30A6/$30A8/$30A9/$30AE/$30AF, best score, "
          "mode, message row; settles the $3089 question.")
def sc_round_idle_expiry(t: TraceRunner) -> None:
    CAP = 6300
    t.start_seq()
    t.seg(5)
    t.hw_sample("after START + 5 settle frames (idle round, no input)")
    t.tshot("start")
    recs: list[dict] = []
    ret_frame = None
    pre_frame = None
    for _ in range(CAP):
        caps = t.tick()
        f = t.frames_total - 1
        osb, blkb = caps["os"], caps["blk"]
        if pre_frame is None and blkb[0x87] == 0x01:
            pre_frame = f
            t.tshot("pre_expiry")
        recs.append({
            "f": f, "sec": blkb[0x87], "div": blkb[0x88], "s89": blkb[0x89],
            "mode": osb[6], "lvl": blkb[0xA6],
            "flags": [blkb[0xA8], blkb[0xA9]], "thr": [blkb[0xAE], blkb[0xAF]],
            "best": [osb[8], osb[9], osb[10]], "score": list(osb[0:6]),
            "timeout": [osb[0x0C], osb[0x0D]],
            "msg": list(caps["scr"][MSG_ROW_OFF:MSG_ROW_OFF + MSG_ROW_LEN]),
        })
        if ret_frame is None and f > 100 and osb[6] == 1:
            ret_frame = f
            t.tshot("return")
            t.hw_sample(f"round-end decision / attract return, frame {f}")
        if ret_frame is not None and f >= ret_frame + 60:
            break
    # change frames are the frames where the NEW value is sampled (b["f"])
    sec_changes = [(b["f"], a["sec"], b["sec"])
                   for a, b in zip(recs, recs[1:]) if a["sec"] != b["sec"]]
    div_wraps = [b["f"] for a, b in zip(recs, recs[1:]) if b["div"] < a["div"]]
    sec_frames = {f for f, _, _ in sec_changes}
    s89_changes = [(b["f"], a["s89"], b["s89"])
                   for a, b in zip(recs, recs[1:]) if a["s89"] != b["s89"]]
    seq = [recs[0]["sec"]] + [b for _, _, b in sec_changes]
    first_zero = next((r["f"] for r in recs if r["sec"] == 0), None)
    d = next((r for r in recs if r["f"] == ret_frame), None)
    d0 = next((r for r in recs if ret_frame is not None
               and r["f"] == ret_frame - 1), None)
    post = [r for r in recs if ret_frame is not None and r["f"] >= ret_frame]

    t.check("timer_3087_bcd_99_to_00",
            seq[0] == 0x99 and seq[-1] == 0x00 and len(seq) == 100
            and all(_bcd_dec(seq[i]) - _bcd_dec(seq[i + 1]) == 1
                    for i in range(len(seq) - 1)),
            f"$3087 BCD ${seq[0]:02X} -> ${seq[-1]:02X}: {len(seq)} values, "
            f"{len(sec_changes)} decrements, one per 60-frame $3088 overflow "
            f"($1027-$1040 INC $3088 / CMP #$3C / SED-SBC-$01 / STA $3087); "
            f"first $00 at frame {first_zero}")
    t.check("timer_3088_divider_60_frames",
            len(div_wraps) == len(sec_changes)
            and all(f in sec_frames for f in div_wraps),
            f"$3088 wrapped {len(div_wraps)} times, each on a frame where $3087 "
            f"decremented (wrapped frames {div_wraps[:3]}...{div_wraps[-3:]}, "
            f"period 60); $3088 freezes at ${recs[-1]['div']:02X} in attract")
    t.check("3089_one_inc_per_second_never_cleared_here",
            len(s89_changes) == len(div_wraps)
            and all(b - a == 1 for _, a, b in s89_changes)
            and {f for f, _, _ in s89_changes} == set(div_wraps)
            and d is not None and d["s89"] == len(s89_changes)
            and recs[-1]["s89"] == d["s89"],
            f"$3089 changed on {len(s89_changes)} frames, +1 each, exactly on the "
            f"{len(div_wraps)} $3088 wraps -- it is the per-second counter of "
            f"$1041 INC $3089 (reached only when $04C6==0, $1022/$1025); value "
            f"{d['s89'] if d else '?'} at the decision and {recs[-1]['s89']} 60 "
            f"frames later: the round end does NOT clear it. No code writes $3089 "
            f"except $1041 (grep: single INC, no STA/LDA); the only clear is the "
            f"$3000-$30FF block clear of INIT_SHARED ($063D-$0650), i.e. at the "
            f"next game start -- so the step-2 outliers $63/$81 are simply 99/129 "
            f"elapsed play-seconds, not a corrupt value")
    t.check("expiry_returns_to_attract_04C6",
            ret_frame is not None and d is not None and d["sec"] == 0x00
            and d["mode"] == 1 and 5900 <= ret_frame <= 6050,
            f"$04C6 0 -> 1 at frame {ret_frame} with $3087 already $00 "
            f"($104D LDA $3087 / BEQ $1056 expiry path); ~5,940 mode-0 frames "
            f"(99 x 60) plus the 13 START/settle frames before the loop")
    thr_exp = bcd_pair(5 + 45)
    t.check("decision_one_vbi_level_threshold_flags",
            d is not None and d0 is not None and d["lvl"] == d0["lvl"] + 1 == 1
            and d["thr"] == thr_exp and d["flags"] == [0, 0] and d["mode"] == 1,
            f"one frame carries all of: $30A6 {d0['lvl'] if d0 else '?'} -> "
            f"{d['lvl'] if d else '?'} ($1089 INC), $30AE/$30AF "
            f"{d0['thr'] if d0 else '?'} -> {d['thr'] if d else '?'} = BCD 50 = "
            f"(5 + 45 x $30A6) re-arm ($108C-$10AE), flags $30A8/$30A9 "
            f"{d['flags'] if d else '?'} (score $00 < threshold -> no bonus, "
            f"$10B2-$10CC zeroed then only INC'd on a qualifying player), mode -> 1 "
            f"($10DF BEQ $1126 -> $1126 LDA #$01 / $1128 STA $04C6)")
    t.check("no_bonus_message_row_when_no_flag",
            d is not None and d0 is not None and d["msg"] == d0["msg"]
            and all(b == 0 for b in d["msg"]),
            f"$26C6-$26DF unchanged across the decision and all-zero "
            f"(decodes '{screen_decode(bytes(d['msg']))}'); the bonus print "
            f"$10E1-$1117 (string $11F1 + digits) never ran, so no "
            f"'NEXT BONUS TIME AT' row appears")
    t.check("best_score_unchanged_no_points",
            d is not None and d["best"] == [0, 0, 0] and recs[0]["best"] == [0, 0, 0],
            f"$04C8-$04CA {recs[0]['best']} -> {d['best'] if d else '?'}: score 0 "
            f"is not greater than best 0, so the copy loop ($1056-$1086, X=1 then "
            f"X=0) leaves it untouched")
    tv0 = (d["timeout"][0] | (d["timeout"][1] << 8)) if d else 0
    tv1 = post[-1]["timeout"][0] | (post[-1]["timeout"][1] << 8) if post else 0
    t.check("attract_timeout_rearmed_at_expiry",
            d is not None and d["timeout"] == [0x00, 0x8F]
            and post and 0 < tv0 - tv1 <= len(post) + 2,
            f"$04CD:$04CC ${tv0:04X} at the decision frame (re-armed $8F00 by "
            f"$10CF-$10D6 before the flag test) then counting down by ~1/frame "
            f"($099D-$09AD) to ${tv1:04X} over {len(post)} attract frames")
    t.check("timer_frozen_at_zero_in_attract",
            bool(post) and all(r["sec"] == 0 for r in post),
            f"$3087 stays $00 for the {len(post)} frames after the return: only "
            f"INIT_SHARED re-arms it ($076A LDA #$99), reached at the next game "
            f"start (see start_during_play) or at the attract timeout re-init")
    t.findings.update({
        "frames_recorded": len(recs),
        "expiry_frame": first_zero,
        "return_frame": ret_frame,
        "pre_expiry_shot_frame": pre_frame,
        "timer_3087_sequence_len": len(seq),
        "timer_3087_first_last": [seq[0], seq[-1]],
        "timer_3088_wraps": len(div_wraps),
        "timer_3089_changes": len(s89_changes),
        "timer_3089_at_decision": d["s89"] if d else None,
        "decision_record": d,
        "decision_record_prev_frame": d0,
        "bonus_message_row_at_decision": screen_decode(bytes(d["msg"])) if d else None,
        "attract_tail_timeout_first_last": [post[0]["timeout"], post[-1]["timeout"]]
        if post else None,
        "attract_tail_records": len(post),
        "rank_row_events": t.rank_events,
    })
    t.hw_sample("end of the idle-round scenario (attract after the return)")
    t.tshot("end")


@scenario("bonus_two_player_highscore",
          "SELECT + START, fire held on BOTH ports: first natural expiry takes the "
          "bonus branch (message row, threshold +$45, $3087=$30), the second expiry "
          "returns to attract; best-score copy + title HIGH SCORE row, scores "
          "persist, then START after the return ($0612 clear + INIT_SHARED).")
def sc_bonus_two_player_highscore(t: TraceRunner) -> None:
    t.key_press("select", 0x04C7, expect=1)
    t.start_seq()
    t.seg(5)
    t.check("select_active_before_start", t.rd8(0x04C7) == 1,
            f"$04C7=${t.rd8(0x04C7):02X} after SELECT 4/20/4")
    t.hw_sample("after SELECT+START+settle, fire not yet held")
    t.tshot("start")
    best0 = list(t.dump(0x04C8, 3))
    t.apply("centre", True, None, joy1={"joy": "centre", "fire": True})
    decisions: list[dict] = []
    hits: list[dict] = []
    score_events: list[dict] = []
    prev_score = list(t.dump(0x04C0, 6))
    prev_shadow = list(t.dump(0x3095, 8))
    prev_tgt = list(t.dump(0x3045, 0x1E))
    prev_best = list(t.dump(0x04C8, 3))
    prev_key: tuple | None = None
    rank_bad: list[tuple] = []
    fire_frames = 0
    cap = 8300
    for _ in range(cap):
        caps = t.tick()
        fire_frames += 1
        f = t.frames_total - 1
        osb, blkb = caps["os"], caps["blk"]
        score = list(osb[0:6])
        if score != prev_score:
            score_events.append({"frame": f, "old": prev_score, "new": score})
            prev_score = score
        shadow = list(blkb[0x95:0x9D])
        tgt = list(blkb[0x45:0x63])
        if tgt != prev_tgt:
            for s in range(3):
                if prev_tgt[3 + s] != 0x08 and tgt[3 + s] == 0x08:
                    hits.append({
                        "frame": f, "target_slot": s,
                        "old_type": prev_tgt[3 + s],
                        "value_table": HIT_VALUE_TABLE[prev_tgt[3 + s]]
                        if prev_tgt[3 + s] < len(HIT_VALUE_TABLE) else None,
                        "shadow_delta": {hex(0x95 + j): [prev_shadow[j], shadow[j]]
                                         for j in range(8)
                                         if shadow[j] != prev_shadow[j]},
                        "shot_life_3023_302A": list(blkb[0x23:0x2B]),
                    })
                    if len(hits) == 1:
                        t.hw_sample(f"first hit (target slot {s}) frame {f}")
            prev_tgt = tgt
        prev_shadow = shadow
        row = screen_decode(bytes(caps["scr"][RANK_ROW_OFF:RANK_ROW_OFF + 8]))
        if row != ADMIRAL_ROW:
            rank_bad.append((f, row))
        best = [osb[8], osb[9], osb[10]]
        key = (blkb[0xA6], blkb[0xA8], blkb[0xA9], blkb[0xAE], blkb[0xAF])
        if (prev_key is not None and f > DECISION_MIN_FRAME and key != prev_key):
            decisions.append({
                "frame": f, "mode": osb[6], "score": score,
                "best": best, "best_prev": prev_best,
                "level_prev": prev_key[0], "level": blkb[0xA6],
                "flags_prev": [prev_key[1], prev_key[2]],
                "flags": [blkb[0xA8], blkb[0xA9]],
                "thr_prev": [prev_key[3], prev_key[4]],
                "thr": [blkb[0xAE], blkb[0xAF]],
                "timer": [blkb[0x87], blkb[0x88], blkb[0x89]],
                "timeout": [osb[0x0C], osb[0x0D]],
                "msg": screen_decode(bytes(caps["scr"][MSG_ROW_OFF:MSG_ROW_OFF
                                                + MSG_ROW_LEN])),
                "msg_bytes": list(caps["scr"][MSG_ROW_OFF:MSG_ROW_OFF + MSG_ROW_LEN]),
            })
            t.hw_sample(f"decision frame {f} ({'bonus' if blkb[0xA8] or blkb[0xA9] else 'return'})")
        prev_key = key
        prev_best = best
        if len(decisions) >= 2 and f >= decisions[-1]["frame"] + 25:
            break
    n_fire = fire_frames
    t.apply("centre", False, None, joy1={"joy": "centre", "fire": False})
    t.input_timeline.append({"frames": n_fire, "joy": "centre", "fire": True,
                             "joy1": {"joy": "centre", "fire": True},
                             "consol": "none", "action": "hold"})
    t.seg(20)                       # settle in attract
    t.tshot("return")
    post = {"frames_after_return": 20,
            "score": list(t.dump(0x04C0, 6)), "best": list(t.dump(0x04C8, 3)),
            "mode": t.rd8(0x04C6),
            "high_row": screen_decode(bytes(t.dump(0x2ED6, 8))),
            "high_bytes": list(t.dump(0x2ED6, 8)),
            "timer": [t.rd8(0x3087), t.rd8(0x3088), t.rd8(0x3089)],
            "level": t.rd8(0x30A6), "thr": [t.rd8(0x30AE), t.rd8(0x30AF)],
            "msg_row": screen_decode(bytes(t.dump(0x26C6, MSG_ROW_LEN)))}
    t.hw_sample("20 frames after the return to attract")
    # START again from attract: VBI $09D6 ($04C6=0, INC $3001) -> main loop
    # $0854 -> $085C -> $0612 (score clear) -> falls into INIT_SHARED $0628.
    t.start_seq()
    t.seg(30)
    after = {"score": list(t.dump(0x04C0, 6)), "best": list(t.dump(0x04C8, 3)),
             "mode": t.rd8(0x04C6), "timer_sec": t.rd8(0x3087),
             "level": t.rd8(0x30A6), "thr": [t.rd8(0x30AE), t.rd8(0x30AF)],
             "flags": [t.rd8(0x30A8), t.rd8(0x30A9)],
             "shot_life": list(t.dump(0x3023, 8)),
             "msg_row": screen_decode(bytes(t.dump(0x26C6, MSG_ROW_LEN)))}
    t.tshot("after_second_start")
    t.hw_sample("30 frames after the second START (fresh round)")

    d1 = decisions[0] if len(decisions) > 0 else None
    d2 = decisions[1] if len(decisions) > 1 else None
    last = decisions[-1] if decisions else None
    # ---- checks ----
    t.check("hits_scored_for_both_players",
            len(score_events) >= 2 and any(
                e["old"][1] != e["new"][1] or e["old"][3] != e["new"][3]
                or e["old"][5] != e["new"][5] for e in score_events),
            f"{len(score_events)} score-change frames in {n_fire} fire-held "
            f"frames; player-1 bytes ($04C1/$04C3/$04C5) changed on "
            f"{sum(1 for e in score_events if e['old'][1] != e['new'][1] or e['old'][3] != e['new'][3] or e['old'][5] != e['new'][5])} "
            f"of them (first: "
            + ", ".join(f"f{e['frame']} " + "->".join(f"{b:02X}" for b in e["new"])
                        for e in score_events[:4]) + ")")
    ok = (d1 is not None and d1["mode"] == 0 and (d1["flags"][0] or d1["flags"][1])
          and d1["level"] == 1 and d1["level_prev"] == 0
          and d1["thr"] == bcd_pair(5 + 45 + 45))
    t.check("first_expiry_takes_bonus_branch", ok,
            (f"frame {d1['frame']}: flags $30A8/$30A9 {d1['flags_prev']} -> "
             f"{d1['flags']} (either set -> stay in game), level $30A6 "
             f"{d1['level_prev']} -> {d1['level']}, mode ${d1['mode']:02X} (0 = "
             f"still playing), threshold {d1['thr_prev']} -> {d1['thr']} = BCD "
             f"{5 + 45 + 45} (re-arm 5+45x$30A6 then +$45, $108C-$10AE + "
             f"$10F4-$1103), $3087=${d1['timer'][0]:02X} (30 s re-arm $111A-$111C)"
             if d1 else "no decision frame observed -- not poked"))
    ok_msg = (d1 is not None and d1["msg"].startswith("NEXT BONUS TIME AT ")
              and d1["msg"][19:25] == _threshold_digits(d1["thr"][0], d1["thr"][1]))
    t.check("bonus_message_row_cells", ok_msg,
            (f"$26C6-$26DF = '{d1['msg']}' (19-char string $11F1 via $10E6-$10F2, "
             f"then 6 digits $1107-$1117/$1260 from $30AF/$30AE/$00); expected "
             f"digits '{_threshold_digits(d1['thr'][0], d1['thr'][1])}' for "
             f"$30AE/$30AF {d1['thr']}; bytes {d1['msg_bytes'][:8]}..."
             if d1 else "no decision frame"))
    ok_ord = (d1 is not None and d1["best"] != d1["best_prev"]
              and d2 is not None)
    t.check("decision_best_copy_same_frame_as_level",
            ok_ord,
            (f"frame {d1['frame']}: best $04C8-$04CA {d1['best_prev']} -> "
             f"{d1['best']} in the SAME frame as $30A6 {d1['level_prev']} -> "
             f"{d1['level']}, threshold {d1['thr_prev']} -> {d1['thr']} and the "
             f"flags -- the static order is best-copy ($1056-$1086) then INC $30A6 "
             f"($1089) then re-arm ($108C-$10AE) then flags ($10B0-$10CC) then the "
             f"branch ($10D9-$10DF); one post-VBI sample cannot separate them, "
             f"only the frame"
             if d1 else "no decision frame"))
    ok2 = (d2 is not None and d2["mode"] == 1 and d2["flags"] == [0, 0]
           and d2["level"] == 2 and d2["level_prev"] == 1
           and d2["thr"] == bcd_pair(5 + 45 * 2) and d2["timer"][0] == 0x00)
    t.check("second_expiry_returns_to_attract", ok2,
            (f"frame {d2['frame']}: flags {d2['flags_prev']} -> {d2['flags']} "
             f"(score below the rearmed threshold), mode -> 1, level "
             f"{d2['level_prev']} -> {d2['level']}, threshold re-armed to BCD "
             f"{5 + 45 * 2} = {d2['thr']} (5+45x$30A6, no +$45), $3087="
             f"${d2['timer'][0]:02X} (expired)" if d2 else
             "only one decision observed -- not poked"))
    exp_best = [max(last["score"][0], last["score"][1]),
                max(last["score"][2], last["score"][3]),
                max(last["score"][4], last["score"][5])] if last else None
    t.check("best_score_pairwise_copy",
            exp_best is not None and post["best"] == exp_best and best0 == [0, 0, 0],
            f"best $04C8-$04CA {best0} -> {post['best']}; last-decision score "
            f"{last['score'] if last else '?'} -> expected pairwise max "
            f"{exp_best} ($1056-$1086: X=1 then X=0, $04CA<=$04C0+X, "
            f"$04C9<=$04C2+X, $04C8<=$04C4+X, copy only when greater)")
    digits = "".join(chr(0x30 + (b >> 4)) + chr(0x30 + (b & 0x0F))
                     for b in (post["best"][2], post["best"][1], post["best"][0]))
    t.check("title_high_score_row_matches_best",
            post["high_row"].startswith(digits),
            f"title row $2ED6-$2EDD codes {post['high_bytes']} -> "
            f"'{post['high_row']}'; expected '{digits}' (print order $04CA,$04C9,"
            f"$04C8 via $0FF5-$1006 + $1358); on screen in "
            f"atari_trace_bonus_two_player_highscore_return.png")
    last_score = last["score"] if last else None
    t.check("scores_persist_into_attract",
            last_score is not None and post["score"] == last_score,
            f"$04C0-$04C5 {post['score']} 20 frames after the return vs the "
            f"last-decision score {last_score}: the attract return does NOT clear "
            f"the scores (they are cleared by the next START via $0612)")
    t.check("start_after_return_clears_and_restarts_round",
            after["score"] == [0] * 6 and after["timer_sec"] == 0x99
            and after["level"] == 0 and after["mode"] == 0,
            f"30 frames after the second START: $04C0-$04C5 {after['score']} "
            f"(cleared by $0612/$061C-$0620), $3087=${after['timer_sec']:02X} "
            f"(re-armed by INIT_SHARED $076A), $30A6={after['level']}, "
            f"$04C6=${after['mode']:02X}; $30AE/$30AF {after['thr']}, flags "
            f"{after['flags']} (all from the $3000-$30FF block clear $063D-$0650)")
    latch_ok, latch_detail = True, []
    for h in hits:
        nz = [k for k, (a, b) in h["shadow_delta"].items() if a == 0 and b != 0]
        if len(nz) != 1:
            latch_ok = False
            latch_detail.append(f"f{h['frame']}: {len(nz)} nonzero shadow bytes "
                                f"{ {k: h['shadow_delta'][k] for k in nz} }")
    t.check("collision_latch_one_shot_on_every_hit", latch_ok and bool(hits),
            "; ".join(latch_detail[:4]) if latch_detail else
            f"{len(hits)} hit frames, each with exactly one $3095-$309C byte going "
            f"0 -> non-zero on the hit frame: "
            + ", ".join(f"f{h['frame']} slot{h['target_slot']} "
                        f"{ {k: v[1] for k, v in h['shadow_delta'].items() if v[0] == 0 and v[1]} }"
                        for h in hits[:6])
            + " (values 04/08 seen for both players' slots; the source of the "
              "non-zero read stays [H], docs/atari_states.md section 4)")
    t.check("rank_row_admiral_throughout", not rank_bad,
            f"$2EB8-$2EBF decoded '{ADMIRAL_ROW}' on every recorded frame"
            if not rank_bad else
            f"non-ADMIRAL rank rows: {rank_bad[:5]} ({len(rank_bad)} frames)")
    t.findings.update({
        "fire_held_frames": n_fire,
        "decisions": decisions,
        "score_events": score_events[:40],
        "score_event_count": len(score_events),
        "hits": hits[:40],
        "hit_count": len(hits),
        "best_before": best0,
        "after_return": post,
        "after_second_start": after,
        "rank_row_non_admiral_frames": rank_bad[:20],
        "rank_row_events": t.rank_events,
    })


@scenario("start_during_play",
          "START, 175 fire-held frames, then START again while the round runs: does "
          "a second START restart the round (VBI $09D6 -> $3001 -> $085C -> $0612 "
          "-> INIT_SHARED) or is it ignored?")
def sc_start_during_play(t: TraceRunner) -> None:
    t.start_seq()
    t.seg(5)
    t.apply("centre", True)
    trace: list[dict] = []
    for _ in range(175):
        caps = t.tick()
        blkb, osb = caps["blk"], caps["os"]
        trace.append({"f": t.frames_total - 1, "sec": blkb[0x87],
                      "lvl": blkb[0xA6], "mode": osb[6],
                      "score": list(osb[0:6]), "lock": blkb[0x3F]})
    before = {"sec": t.rd8(0x3087), "lvl": t.rd8(0x30A6),
              "score": list(t.dump(0x04C0, 6)), "mode": t.rd8(0x04C6),
              "flags": [t.rd8(0x30A8), t.rd8(0x30A9)],
              "thr": [t.rd8(0x30AE), t.rd8(0x30AF)]}
    t.tshot("before_second_start")
    # second START while the round is running (fire still held on port 0)
    for _ in range(4):
        t.apply("centre", True, "start")
        caps = t.tick()
        trace.append({"f": t.frames_total - 1, "sec": caps["blk"][0x87],
                      "lvl": caps["blk"][0xA6], "mode": caps["os"][6],
                      "score": list(caps["os"][0:6]),
                      "lock": caps["blk"][0x3F], "note": "start held"})
    t.apply("centre", True, None)
    for _ in range(40):
        caps = t.tick()
        trace.append({"f": t.frames_total - 1, "sec": caps["blk"][0x87],
                      "lvl": caps["blk"][0xA6], "mode": caps["os"][6],
                      "score": list(caps["os"][0:6]),
                      "lock": caps["blk"][0x3F]})
    after = {"sec": t.rd8(0x3087), "lvl": t.rd8(0x30A6),
             "score": list(t.dump(0x04C0, 6)), "mode": t.rd8(0x04C6),
             "shot_life": list(t.dump(0x3023, 8)),
             "ammo": t.rd8(0x3041), "lock": t.rd8(0x303F),
             "flags": [t.rd8(0x30A8), t.rd8(0x30A9)],
             "thr": [t.rd8(0x30AE), t.rd8(0x30AF)]}
    t.apply("centre", False)
    modes = {r["mode"] for r in trace}
    restart_frames = [r["f"] for r in trace
                      if r["sec"] == 0x99 and r["f"] > 100]
    t.check("second_start_never_returns_to_attract", modes == {0},
            f"$04C6 values seen over the {len(trace)} recorded frames: "
            f"{sorted(hex(m) for m in modes)} (the VBI $09D6-$09E2 writes $04C6=0 "
            f"whenever START is held, and nothing sets it back while the round runs)")
    t.check("second_start_restarts_the_round",
            before["sec"] != 0x99 and after["sec"] == 0x99 and bool(restart_frames),
            f"before: $3087=${before['sec']:02X}; after: $3087=${after['sec']:02X}; "
            f"$3087 is back at $99 from frame {restart_frames[0] if restart_frames else '?'} "
            f"(= the frame after the held START) -- INIT_SHARED $0628 ran again "
            f"($076A LDA #$99 / STA $3087) via main-loop $0854 -> $085C -> $0612, "
            f"which falls through into $0628; $30A6 stayed {before['lvl']} -> "
            f"{after['lvl']}")
    t.check("second_start_clears_scores_and_gun_state",
            after["score"] == [0] * 6 and after["lock"] == 0,
            f"$04C0-$04C5 {before['score']} -> {after['score']} ($0612/$061C-$0620 "
            f"clears the six score bytes), reload lock $303F "
            f"{after['lock']} and ammo $3041=${after['ammo']:02X} after the $3000-"
            f"$30FF block clear ($063D-$0650); shot slots {after['shot_life']}")
    t.findings.update({
        "before": before, "after": after,
        "restart_frame": restart_frames[0] if restart_frames else None,
        "trace": trace,
        "mode_values_seen": sorted(hex(m) for m in modes),
    })
    t.tshot("end")


SCENARIOS_ORDER = ["title_attract", "title_option", "title_select",
                   "play_idle", "play_fire", "play_move", "p2_fire",
                   "attract_timeout",
                   # second half (round end / bonus / high score)
                   "round_idle_expiry", "bonus_two_player_highscore",
                   "start_during_play"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="all",
                    help="all, or a comma-separated list of scenario names")
    ap.add_argument("--token", default=None, help="altirra-bridge token file path")
    ap.add_argument("--no-quit", action="store_true",
                    help="leave the emulator/server running (debug)")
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
    total_checks = total_ok = 0
    failed = 0
    t_run = time.time()
    xex_sha = sha256_bytes(al.XEX_PATH.read_bytes())
    for name in names:
        desc, fn = SCENARIOS[name]
        print(f"\n=== {name}: {desc} ===", flush=True)
        t0 = time.time()
        r = TraceRunner(a)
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
        # neutral inputs, then a final hardware sample
        try:
            a.joy(0, "centre", fire=False)
            a.joy(1, "centre", fire=False)
            a.consol()
            r.hw_sample("scenario end, inputs released")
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
                "runner": "tools/atari_trace.py",
                "boot_recipe": "config(video,ntsc); fresh(); boot(XEX); frame(320) "
                               "+ ready check ($04C6=1,$3000=1,VVBLKD=$0965,"
                               "$3087=$99,$3088=$00); real input only "
                               "(a.joy/a.consol), no pokes",
                "boot_wait_frames": 320,
                "frames_captured": len(r.frames_data),
                "input_timeline": r.input_timeline,
                "sampling": "frame i is sampled after the a.frame(1) gate for that "
                            "frame completes, i.e. after the frame was displayed and "
                            "its deferred VBI (VVBLKD $0965) ran -- same point as "
                            "tools/atari_states.py; the $3095-$309C shadow therefore "
                            "holds that frame's VBI copy of GTIA $D000-$D007 "
                            "(HITCLR already written), and the hardware samples "
                            "(hw_samples, boundary/event frames only) see the "
                            "post-VBI latch state. Note: Altirra's gtia()/pmg() "
                            "position readback returned $00 in probes even though "
                            "HPOSP0-3 carry $303B-$303E; the RAM copies are the "
                            "source of truth (docs/atari_traces.md).",
                "format": {
                    "frames": "list of per-frame records. Record 0 carries "
                              "\"full\": {region: [bytes...]} for all regions; "
                              "every later record carries only changed bytes as "
                              "{region: {offset_decimal: value}} (absent region or "
                              "record = unchanged). Reconstruction: start from "
                              "record 0, apply each record's diffs in order.",
                    "regions": {nm: {"addr": f"${ad:04X}", "len": ln}
                                for nm, ad, ln in REGIONS},
                    "derived": {
                        "display_list": "disp[0x1F:0x63] = $051F-$0562 (SDLSTL); "
                                        "the 16 HSCROL-row LMS pointers are the "
                                        "16-bit LE operands at entry+1/+2 of DL "
                                        "entries $0528,$052B,$052E,$0531,$0534,"
                                        "$0537,$053A,$053D,$0540,$0543,$0546,"
                                        "$0549,$0550,$0553,$0556,$0559 (same list "
                                        "as tools/atari_raster_trace.py)",
                        "hscrol_counters": "blk[0x08:0x16] = $3008-$3015 SCROLL_TAB "
                                           "(DLI bands read $3008,X / $3009,X)",
                        "collision_shadow": "blk[0x95:0x9D] = $3095-$309C (VBI copy "
                                            "of GTIA $D000-$D007, $09B8, then HITCLR "
                                            "$09C3)",
                        "sfx_counters": "blk[0x84:0x86] = $3084/$3085",
                        "scroll_phase": "blk[0x7B] = $307B",
                        "boat_x": "blk[0x3B:0x3F] = $303B-$303E (HPOSP0-3 source)",
                        "shot_slots": "life blk[0x23:0x2B]=$3023-$302A; X "
                                      "blk[0x2B:0x33]=$302B-$3032 (slots 0-3: P0 "
                                      "ammo path $3041, slots 4-7: P1 ammo $3042; "
                                      "$302F-$3032 -> HPOSP0-3 via DLI band-4 $1462)",
                        "player_x": "blk[0x8D:0x8F] = $308D/$308E",
                        "rank_row": "scr[0x9B8:0x9C0] = $2EB8-$2EBF",
                        "title_ptrs": "zp[0x7C:0x80] = $00CA-$00CD (message/bonus "
                                      "pointers, set $0B62-$0B88)",
                        "palette_masks": "zp[0x00:0x02] = $004E/$004F",
                        "pageflip_strip": "disp[0x3A:0x4C] = $053A-$054B (patched "
                                          "from $2500 each attract VBI, $09C6-$09D4)",
                    },
                    "compaction": "one JSON per scenario, compact separators; "
                                  "constant blocks cost nothing after frame 0; "
                                  "hw_samples are boundary/event snapshots, not "
                                  "per-frame (docs/atari_traces.md).",
                },
                "checks_passed": f"{n_ok}/{len(r.checks)}",
            },
            "checks": r.checks,
            "findings": r.findings,
            "hw_samples": r.hw_samples,
            "screenshots": r.screenshots,
            "frames": r.frames_data,
        }
        out = OUT_DIR / f"atari_trace_{name}.json"
        out.write_text(json.dumps(payload, separators=(",", ":")) + "\n",
                       encoding="utf-8")
        size_kb = out.stat().st_size / 1024
        print(f"  -> {out.relative_to(WORKSPACE).as_posix()} ({size_kb:.0f} KB), "
              f"{len(r.frames_data)} frames, {time.time() - t0:.0f}s, "
              f"{n_ok}/{len(r.checks)} checks", flush=True)

    # release inputs, then quit the server we used
    try:
        a.consol()
        a.joy(0, "centre", fire=False)
        a.joy(1, "centre", fire=False)
    except Exception:  # noqa: BLE001
        pass
    print(f"\ntotal: {total_ok}/{total_checks} checks passed; "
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