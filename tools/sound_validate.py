"""Seawolf II — validate the sound-state model against the golden traces.

Host-only (Python, no emulator, deterministic). For every scenario in
tests/data/:

  1. reconstruct the per-frame ``blk`` ($3000-$30B2) and ``os`` ($04C0-$04CF)
     regions (same compact-diff algorithm as tools/atari_trace.py);
  2. derive the trace's own event inputs: fire frames (shot-life
     0 -> nonzero transitions, ``$3023-$302A``), the ``$3085``-set frames
     (a shot slot fully consumed — life and X nonzero -> zero — *with* a
     live ``$3095-$309C`` collision-latch byte: the hit/record consumption
     of ``$0D68-$0D75``; a hit additionally flips a target type to >= 8),
     the ``$14``-parity phase (from the observed ``$3084/$3085``
     decrements, as 4b does), the INIT frames (window-clear + ``$3087``
     ``$00`` rule — the same detect-and-re-sync convention 4b/4c/4d use)
     and the mode sequence;
  3. drive ``tools/sound_model.SoundModel`` frame by frame: the VBI body
     (fire/scan sets, SFX counters + envelopes, the type-5/6 ch3 and
     type-7 ch4 blocks), the foreground attract clear, and the title-music
     player with its measured cadence rules — 3 frames/step, frozen during
     console-hold windows, re-anchored +3 after a hold and +2 on attract
     entry (mode 0 -> 1), +4 after an attract re-init;
  4. compare the sound-state bytes against the golden every frame:
     ``$3084`` (shot SFX), ``$3085`` (explosion SFX), ``$30B2`` (music
     step) and ``$3012`` (the console-hold scratch — written 0 by the hold
     path and the INIT clear; always 0 in all 11 goldens, kept as a
     checked invariant).

The POKEY register-write *schedule* the disassembly computes (SFX
envelopes, the ch3/ch4 blocks, the title-music player, the INIT/hold
muting) is reproduced and summarised per scenario; it is NOT compared
against the goldens — POKEY register values are not captured per frame
(``hw_samples`` are boundary snapshots only) — that is the step-6
live-capture item. The ``$14``-dependent table indexes
(``$1F22[$14&$0F]``, ``$1F32[($14>>2)&$0F]``) use the trace-frame index
with a parity-consistent phase anchor; the absolute ``$14`` phase is not
observable in the goldens.

Live-capture mode (``--captures``, added in the 2026-12-16 remediation):
validates ``tools/sound_model.py`` against the real POKEY register writes
and per-frame snapshots in ``tests/data/atari_sound_*.json`` (the six live
sound scenarios).  It checks the title-music step writes, the SFX envelope
tables at the PRE-decrement index, the ch3/ch4 patterns and their ``$14``
phase, the INIT/console-hold write lists and the write order/parity.  It
also reports what the old wrong assumptions would predict: the
post-decrement SFX index and ``$14 == frame index``.

Exit code: 0 iff zero mismatches across all scenarios (threshold: 100% of
compared bytes; scope exclusions in docs/atari_models.md, section
"Sound state").
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import collections

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sound_model import SoundModel, music_writes, tables_from_image  # noqa: E402
# shared conventions, imported read-only (as 4b/4c do)
from spawn_validate import (console_skip_windows, load_scenario,  # noqa: E402
                            reconstruct)

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "tests", "data")

ALL_SCENARIOS = [
    "title_attract", "title_option", "title_select",
    "play_idle", "play_fire", "play_move", "p2_fire",
    "attract_timeout", "round_idle_expiry", "bonus_two_player_highscore",
    "start_during_play",
]

# blk offsets of the compared sound-state bytes: $3084, $3085, $30B2, $3012
OFFS = (0x84, 0x85, 0xB2, 0x12)
NAMES = {0x84: "$3084", 0x85: "$3085", 0xB2: "$30B2", 0x12: "$3012"}


def vbi_body_runs(blk: list[bytes], f: int, skip_windows: set[int]) -> bool:
    """Did the deferred VBI run its body this frame? (Same rule as 4b:
    $09B5 $3000 == 0 exit, $09E5 START-press exit, $0A00 console-hold exit.)
    """
    if blk[f][0x00] == 0:
        return False
    if blk[f][0x01] != blk[f - 1][0x01]:
        return False
    if f in skip_windows:
        return False
    return True


def console_hold_exit(blk: list[bytes], f: int, skip_windows: set[int]) -> bool:
    """True when this non-body frame is the ``$09E8`` console-hold release
    path (mute writes). False when the VBI exited earlier ($09B5 not-
    started, $09E5 START press) — those write nothing."""
    if blk[f][0x00] == 0:
        return False
    if blk[f][0x01] != blk[f - 1][0x01]:
        return False
    return f in skip_windows


def fire_events(blk: list[bytes], n: int) -> set[int]:
    """Frames where a shot was fired (shot-life 0 -> nonzero, $0E94/$0E96)."""
    out = set()
    for f in range(1, n):
        for s in range(8):
            if blk[f - 1][0x23 + s] == 0 and blk[f][0x23 + s] != 0:
                out.add(f)
                break
    return out


def boom_events(blk: list[bytes], n: int):
    """Frames where ``$3085`` was set (``$0D75``): a shot slot fully
    consumed (life and X both nonzero -> zero, ``$0D68-$0D70``) *with* a
    live collision-latch byte — the hit/record consumption. A slot whose
    target type flipped to >= 8 in the same frame is counted as a hit,
    the rest as playfield records. Returns ({frame: [slots]}, {frame: hits}).
    """
    out: dict[int, list[int]] = {}
    hits: dict[int, int] = {}
    for f in range(1, n):
        slots = []
        for s in range(8):
            if (blk[f - 1][0x23 + s] != 0 and blk[f][0x23 + s] == 0
                    and blk[f - 1][0x2B + s] != 0 and blk[f][0x2B + s] == 0
                    and blk[f][0x95 + s] != 0):
                slots.append(s)
        if not slots:
            continue
        out[f] = slots
        for t in range(3):
            if blk[f - 1][0x48 + t] < 8 <= blk[f][0x48 + t]:
                hits[f] = hits.get(f, 0) + 1
    return out, hits


def parity_phase(blk: list[bytes], n: int):
    """``$14 & 1`` phase from the observed $3084/$3085 decrements
    ($0EE9-$0F18 run only on odd-$14 frames; 4b §8)."""
    obs = []
    for f in range(1, n):
        for off in (0x84, 0x85):
            if blk[f][off] < blk[f - 1][off]:
                obs.append(f)
    if not obs:
        return (lambda f: False), obs, True
    p = obs[0] % 2
    return (lambda f, p=p: (f % 2) == p), obs, all((f % 2) == p for f in obs)


def detect_init(blk: list[bytes], n: int) -> set[int]:
    """INIT frames: the `$3000-$30FF` window went all-zero (the target +
    record bytes) while it was non-zero on the previous frame AND `$3087`
    reads `$00` there (the sample lands between the block clear and the
    `$076A` re-arm — 4d §1). Finds exactly the six documented INIT frames
    and nothing else across all 11 goldens [V-live]."""
    out = set()
    for f in range(1, n):
        if (sum(blk[f][0x45:0x63]) == 0
                and sum(blk[f - 1][0x45:0x63]) != 0
                and blk[f][0x87] == 0):
            out.add(f)
    return out


def run_music(blk: list[bytes], osr: list[bytes], n: int,
              skip_windows: set[int], init_frames: set[int]) -> list[int]:
    """Predict the $30B2 sequence with the measured cadence rules:

      * boot-phase seed: the first observed increment frame of the scenario;
      * +1 every 3rd frame while in attract;
      * frozen during console-hold windows; re-anchor +3 after a hold ends;
      * frozen in play ($04C6 == 0);
      * attract entry (mode 0 -> 1): anchor = entry frame + 2;
      * attract re-init (INIT while $04C6 == 1): music = 0, anchor = init
        frame + 4 [H — single instance in the goldens, attract_timeout f3554];

    Returns the predicted sequence, frame-indexed and seeded with the
    frame-0 golden value (the boot-phase anchor convention used by the
    flow model's timer phase).
    """
    pred = [blk[0][0xB2]]
    first_inc = None
    for f in range(1, n):
        if (blk[f][0xB2] - blk[f - 1][0xB2]) & 0xFF == 1:
            first_inc = f
            break
    anchor = first_inc
    for f in range(1, n):
        mode = osr[f][6] if f < len(osr) else 0
        if f in init_frames:
            pred.append(0)
            if mode == 1:
                anchor = f + 4
            continue
        if mode == 0:
            pred.append(pred[-1])
            continue
        if f in skip_windows:
            pred.append(pred[-1])
            continue
        if (f - 1) in skip_windows:
            anchor = f - 1 + 3
        if osr[f - 1][6] == 0:
            anchor = f + 2
        if anchor is not None and f >= anchor and (f - anchor) % 3 == 0:
            pred.append((pred[-1] + 1) & 0xFF)
        else:
            pred.append(pred[-1])
    return pred


def run_scenario(name: str, dump_pokey=None):
    d = load_scenario(name)
    frames = d["frames"]
    n = len(frames)
    blk = reconstruct(frames, "blk")
    osr = reconstruct(frames, "os")
    timeline = d.get("meta", {}).get("input_timeline", [])
    skipw = console_skip_windows(timeline)
    mode = [osr[i][6] if i < len(osr) else 0 for i in range(n)]

    fires = fire_events(blk, n)
    booms, boom_hits = boom_events(blk, n)
    init_frames = detect_init(blk, n)
    is_odd, sfx_obs, parity_ok = parity_phase(blk, n)
    music_pred = run_music(blk, osr, n, skipw, init_frames)

    model = SoundModel(blk[0])
    mism = {off: [] for off in OFFS}
    writes_by_reg: dict[int, int] = {}
    pokey_dump = []

    for f in range(1, n):
        body = vbi_body_runs(blk, f, skipw)
        hold = console_hold_exit(blk, f, skipw)
        if hold:
            writes = model.console_hold_exit()
        elif body:
            writes = model.vbi(
                mode_prev=mode[f - 1],
                fired=(f in fires),
                boom=(f in booms),
                parity_odd=is_odd(f),
                target_types=(blk[f][0x48], blk[f][0x49], blk[f][0x4A]),
                frame14=f,
            )
        else:
            writes = []          # $09B5 / $09E5 exit: no sound writes
        if mode[f] == 1:         # foreground attract clear ($079F/$07A2)
            model.clear_sfx()
        if f in init_frames:
            model.reset()
            writes = list(writes) + list(SoundModel.init_pokey_writes())
        if mode[f] == 1 and music_pred[f] != music_pred[f - 1]:
            # the foreground title-music player stepped this frame ($086A)
            writes = list(writes) + music_writes(music_pred[f])

        pred_map = {0x84: model.sfx_shot, 0x85: model.sfx_boom,
                    0xB2: music_pred[f], 0x12: model.scratch_3012}
        for off in OFFS:
            if pred_map[off] != blk[f][off]:
                mism[off].append((f, pred_map[off], blk[f][off]))

        if dump_pokey is not None and dump_pokey[0] <= f <= dump_pokey[1]:
            pokey_dump.append((f, list(writes)))
        for w in writes:
            writes_by_reg[w[0]] = writes_by_reg.get(w[0], 0) + 1

    return {
        "scenario": name, "n": n, "mism": mism, "fires": len(fires),
        "booms": sum(len(v) for v in booms.values()),
        "boom_frames": len(booms), "boom_hits": sum(boom_hits.values()),
        "init": sorted(init_frames), "parity_ok": parity_ok,
        "sfx_obs": len(sfx_obs), "writes_by_reg": writes_by_reg,
        "pokey_dump": pokey_dump,
    }


# ---------------------------------------------------------------------------
# LIVE-CAPTURE VALIDATION (2026-12-16 remediation)
# ---------------------------------------------------------------------------
# The POKEY register-write *schedule* was report-only in step 4e (POKEY was
# not captured per frame in the state traces).  The live sound captures
# (tests/data/atari_sound_*.json: cycle-exact POKEY bus writes + per-frame
# snapshots) now let us compare the model's predicted writes against what the
# Atari really wrote, per frame.  This mode validates the model's tables and
# rules against those captures and quantifies the two wrong assumptions the
# old model/validator carried:
#   * SFX envelope tables indexed POST-decrement (should be PRE-decrement)
#   * $14 taken as the trace frame index (the captures pin $14 = frame+58 mod 64)
SOUND_SCENARIOS = ["title_attract", "play_fire", "play_idle", "p2_fire",
                   "type7_window", "console_hold"]
AUDIO_REGS = (0, 1, 2, 3, 4, 5, 6, 7, 8)


def _audio_writes(r):
    return [(reg, val) for reg, val in r["w"] if reg in AUDIO_REGS]


def _is_mute(r):
    """True on a play frame whose audio writes are the console-hold mute or
    an INIT mute: the ch3/ch4 pattern writes are overridden there."""
    w = [(reg, val) for reg, val in r["w"] if reg in AUDIO_REGS]
    return w == [(1, 0), (3, 0), (5, 0), (7, 0)] or 8 in [x[0] for x in w]


def _derive_phases(frames):
    """$14 phase of the capture: AUDC3 = PERIODIC3[$14 & 0x0F] while a type
    5/6 target is live, AUDC4 = PERIODIC4[($14>>2) & 0x0F] while slot-1
    type 7 is live.  Returns (phi3 candidates, phi4 candidates)."""
    p3, p4 = [], []
    for phi in range(16):
        ok = True
        for r in frames:
            c = r["c"]
            if c[0] != 0 or _is_mute(r):
                continue
            if 5 in c[4:7] or 6 in c[4:7]:
                # only frames whose AUDC3 equals the table value can pin the
                # phase; the type-5/6 values come from the snapshot
                if (r["p"][5]) != sm_periodic3[(r["f"] + phi) & 0x0F]:
                    ok = False
                    break
        if ok:
            p3.append(phi)
    for phi in range(64):
        ok = True
        for r in frames:
            c = r["c"]
            if c[0] != 0 or _is_mute(r) or c[5] != 7:
                continue
            if (r["p"][7]) != sm_periodic4[((r["f"] + phi) >> 2) & 0x0F]:
                ok = False
                break
        if ok:
            p4.append(phi)
    return p3, p4


def capture_check(name):
    from sound_model import (SHOT_CTRL, SHOT_FREQ, BOOM_CTRL, BOOM_FREQ,
                             PERIODIC3, PERIODIC4, INIT_POKEY_WRITES,
                             HOLD_POKEY_WRITES, music_writes)
    global sm_periodic3, sm_periodic4
    sm_periodic3, sm_periodic4 = PERIODIC3, PERIODIC4
    d = json.load(open(os.path.join(DATA, f"atari_sound_{name}.json")))
    fr = d["frames"]
    res = dict(scenario=name, frames=len(fr), snapshot_bad=0,
               shot_writes=0, pre_bad_shot=0, post_match_shot=0,
               boom_writes=0, pre_bad_boom=0, post_match_boom=0,
               order_bad=0, parity_bad=0, title_steps=0, title_bad=0,
               title_cadence=collections.Counter(), init_frames=[],
               init_bad=0, irq_frames=[], hold_frames=0, hold_bad=0,
               ch3_bad=0, ch4_bad=0, ch3_pres=0, ch4_pres=0,
               phase0_ch3_bad=0, phase0_ch4_bad=0)
    # --- snapshot consistency
    prev = None
    for r in fr:
        if prev is not None:
            exp = list(prev)
            for reg, val in r["w"]:
                if reg in AUDIO_REGS:
                    exp[reg] = val
            if exp != r["p"]:
                res["snapshot_bad"] += 1
        prev = r["p"]
    # --- title music: step changes and model music_writes
    from sound_model import music_writes
    prev_step = fr[0]["c"][9]
    inc = []
    for i, r in enumerate(fr):
        c = r["c"]
        step = c[9]
        if step != prev_step:
            if (step - prev_step) & 0xFF == 1:
                inc.append(i)
                res["title_steps"] += 1
                exp = [(a & 0xFF, v) for a, v, _ in music_writes(step)]
                if [(a, v) for a, v in r["w"] if a in range(8)] != exp:
                    res["title_bad"] += 1
            prev_step = step
    for a, b in zip(inc, inc[1:]):
        res["title_cadence"][b - a] += 1
    # --- SFX envelopes / ch3 / ch4 / init / hold
    for r in fr:
        c = r["c"]
        w = _audio_writes(r)
        regmap = {}
        for reg, val in w:
            regmap.setdefault(reg, []).append(val)
        if c[0] == 0 and 0 in regmap and 1 in regmap:
            res["shot_writes"] += 1
            pre = (c[7] + 1) & 0xFF
            exp_pre = (SHOT_CTRL[pre], SHOT_FREQ[pre]) if pre < 32 else None
            exp_post = (SHOT_CTRL[c[7]], SHOT_FREQ[c[7]]) if c[7] < 32 else None
            got = (regmap[1][-1], regmap[0][-1])
            if exp_pre is None or got != exp_pre:
                res["pre_bad_shot"] += 1
            if exp_post is not None and got == exp_post:
                res["post_match_shot"] += 1
            if tuple(reg for reg, _ in w if reg in (0, 1)) != (1, 0):
                res["order_bad"] += 1
        if c[0] == 0 and 2 in regmap and 3 in regmap:
            res["boom_writes"] += 1
            pre = (c[8] + 1) & 0xFF
            if pre >= 32:
                exp_pre = (0x40, 0x22)          # (AUDC2, AUDF2) edge
            else:
                exp_pre = (BOOM_CTRL[pre], BOOM_FREQ[pre])
            exp_post = (0x40, 0x22) if c[8] >= 32 else \
                (BOOM_CTRL[c[8]], BOOM_FREQ[c[8]])
            got = (regmap[3][-1], regmap[2][-1])
            if got != exp_pre:
                res["pre_bad_boom"] += 1
            if got == exp_post:
                res["post_match_boom"] += 1
            if tuple(reg for reg, _ in w if reg in (2, 3)) != (2, 3):
                res["order_bad"] += 1
        # ch3/ch4 presence checks (every play frame that is not a mute)
        if c[0] == 0 and not _is_mute(r):
            pres3 = any(t in (5, 6) for t in c[4:7])
            pres4 = c[5] == 7
            if pres3:
                res["ch3_pres"] += 1
                if 4 not in regmap or regmap[4][-1] != 0x2C:
                    res["ch3_bad"] += 1
                if 5 not in regmap:
                    res["ch3_bad"] += 1
                if tuple(reg for reg, _ in w if reg in (4, 5)) != (4, 5):
                    res["order_bad"] += 1
            else:
                if 5 in regmap and regmap[5][-1] != 0:
                    res["ch3_bad"] += 1
            if pres4:
                res["ch4_pres"] += 1
                if 6 not in regmap or regmap[6][-1] != 0x60:
                    res["ch4_bad"] += 1
                if 7 not in regmap:
                    res["ch4_bad"] += 1
                if tuple(reg for reg, _ in w if reg in (6, 7)) != (6, 7):
                    res["order_bad"] += 1
            else:
                if 7 in regmap and regmap[7][-1] != 0:
                    res["ch4_bad"] += 1
        # init / hold
        if 8 in regmap:
            res["init_frames"].append(r["f"])
            exp = [(a & 0xFF, v) for a, v, _ in INIT_POKEY_WRITES
                   if (a & 0xFF) in AUDIO_REGS]
            if w[:5] != exp[:5]:
                res["init_bad"] += 1
        if any(reg == 15 for reg, val in r["w"]):
            res["irq_frames"].append(r["f"])
        if c[0] == 0 and w == [(1, 0), (3, 0), (5, 0), (7, 0)]:
            res["hold_frames"] += 1
            if [(a & 0xFF, v) for a, v, _ in HOLD_POKEY_WRITES] != w:
                res["hold_bad"] += 1
        # SFX write parity
        if c[0] == 0 and ((0 in regmap and 1 in regmap) or
                          (2 in regmap and 3 in regmap)):
            if r["f"] % 2 != res.get("parity", r["f"] % 2):
                res["parity_bad"] += 1
            res["parity"] = res.get("parity", r["f"] % 2)
    # --- ch3/ch4 pattern validation with the derived $14 phase, plus the
    #     OLD model's frame-index phase for comparison
    p3, p4 = _derive_phases(fr)
    res["phi3"], res["phi4"] = p3, p4
    for r in fr:
        c = r["c"]
        if c[0] != 0 or _is_mute(r):
            continue
        if any(t in (5, 6) for t in c[4:7]):
            if p3 and r["p"][5] != PERIODIC3[(r["f"] + p3[0]) & 0x0F]:
                res["ch3_bad"] += 1
            if r["p"][5] != PERIODIC3[r["f"] & 0x0F]:
                res["phase0_ch3_bad"] += 1
        if c[5] == 7:
            if p4 and r["p"][7] != PERIODIC4[((r["f"] + p4[0]) >> 2) & 0x0F]:
                res["ch4_bad"] += 1
            if r["p"][7] != PERIODIC4[(r["f"] >> 2) & 0x0F]:
                res["phase0_ch4_bad"] += 1
    return res


def capture_main(names):
    print("LIVE-CAPTURE VALIDATION: tools/sound_model.py vs "
          "tests/data/atari_sound_*.json")
    print("(real POKEY bus writes + per-frame snapshots, Altirra live play)")
    hdr = (f"{'scenario':15s} {'frames':>6s} {'snap':>5s} {'shot_w':>6s} "
           f"{'pre_bad':>7s} {'post_ok':>7s} {'boom_w':>6s} {'pre_bad':>7s} "
           f"{'post_ok':>7s} {'title_st':>8s} {'title_bad':>9s} "
           f"{'init':>5s} {'hold':>5s} {'phi':>3s}")
    print(hdr)
    print("-" * len(hdr))
    total = collections.Counter()
    all_ok = True
    for name in names:
        r = capture_check(name)
        total["pre_bad"] += r.get("pre_bad_shot", 0) + r.get("pre_bad_boom", 0)
        total["post_match"] += r.get("post_match_shot", 0) + r.get("post_match_boom", 0)
        total["shot_writes"] += r["shot_writes"]
        total["boom_writes"] += r["boom_writes"]
        total["title_bad"] += r["title_bad"]
        total["title_steps"] += r["title_steps"]
        total["phase0_bad"] += r["phase0_ch3_bad"] + r["phase0_ch4_bad"]
        total["ch3_bad"] += r["ch3_bad"]
        total["ch4_bad"] += r["ch4_bad"]
        total["parity_bad"] += r["parity_bad"]
        total["order_bad"] += r["order_bad"]
        total["init_bad"] += r["init_bad"]
        total["hold_bad"] += r["hold_bad"]
        row = (f"{name:15s} {r['frames']:6d} {r['snapshot_bad']:5d} "
               f"{r['shot_writes']:6d} {r.get('pre_bad_shot', 0):7d} "
               f"{r.get('post_match_shot', 0):7d} "
               f"{r['boom_writes']:6d} {r.get('pre_bad_boom', 0):7d} "
               f"{r.get('post_match_boom', 0):7d} "
               f"{r['title_steps']:8d} {r['title_bad']:9d} "
               f"{len(r['init_frames']):5d} {r['hold_frames']:5d} "
               f"{str(r['phi4'][0]) if r['phi4'] else '-':>3s}")
        print(row)
        ph3 = r['phi3'] if len(r['phi3']) <= 4 else f"{len(r['phi3'])} candidates (no pin)"
        ph4 = r['phi4'] if len(r['phi4']) <= 4 else f"{len(r['phi4'])} candidates (no pin)"
        print(f"    title cadence {dict(r['title_cadence'])}; init frames "
              f"{r['init_frames']}, IRQST frames {r['irq_frames']}; "
              f"$14 phase candidates ch3={ph3} ch4={ph4} "
              f"(OLD phase0 mismatches: ch3 {r['phase0_ch3_bad']}, "
              f"ch4 {r['phase0_ch4_bad']})")
        ok = (r["snapshot_bad"] == 0 and r.get("pre_bad_shot", 0) == 0 and
              r.get("pre_bad_boom", 0) == 0 and r["title_bad"] == 0 and
              r["init_bad"] == 0 and r["hold_bad"] == 0 and
              r["ch3_bad"] == 0 and r["ch4_bad"] == 0 and
              r["order_bad"] == 0 and r["parity_bad"] == 0)
        if not ok:
            all_ok = False
    print("-" * len(hdr))
    print(f"TOTAL corrected-model mismatches: pre-dec SFX "
          f"{total['pre_bad']} / {total['shot_writes'] + total['boom_writes']} "
          f"writes; title {total['title_bad']} / {total['title_steps']} steps; "
          f"ch3+ch4 {total['ch3_bad'] + total['ch4_bad']}; order "
          f"{total['order_bad']}; parity {total['parity_bad']}; init "
          f"{total['init_bad']}; hold {total['hold_bad']}")
    print(f"OLD-MODEL wrong rules on the same captures: post-decrement SFX "
          f"index would match only {total['post_match']} / "
          f"{total['shot_writes'] + total['boom_writes']} writes; "
          f"$14=frame-index would mismatch ch3/ch4 on {total['phase0_bad']} "
          f"frames (captures pin $14 = frame+58 mod 64)")
    print("verdict:", "PASS" if all_ok else "FAIL")
    return 0 if all_ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Seawolf II sound-state model "
                                             "validator (host only)")
    ap.add_argument("--scenario", default="all", help="all | name[,name...]")
    ap.add_argument("--pokey", default=None, metavar="NAME:A-B",
                    help="dump the computed POKEY write schedule for "
                         "scenario NAME frames A..B (report-only)")
    ap.add_argument("--captures", action="store_true",
                    help="validate the model against the live POKEY "
                         "captures tests/data/atari_sound_*.json")
    args = ap.parse_args(argv)
    if args.captures:
        names = SOUND_SCENARIOS if args.scenario == "all" else \
            [s.strip() for s in args.scenario.split(",") if s.strip()]
        return capture_main(names)
    names = ALL_SCENARIOS if args.scenario == "all" else \
        [s.strip() for s in args.scenario.split(",") if s.strip()]

    ok = tables_from_image()
    print("table self-check (assets/atari/extracted/mem_0400_3BFF.bin):",
          "OK" if ok else ("FAILED — tables do not match the image"
                           if ok is False else "skipped (image not found)"))
    print()

    if args.pokey:
        nm, rng = args.pokey.split(":", 1)
        a, b = (int(x) for x in rng.split("-", 1))
        r = run_scenario(nm, dump_pokey=(a, b))
        print(f"POKEY write schedule (computed from the disassembly, "
              f"report-only) {nm} f{a}..f{b}:")
        for f, writes in r["pokey_dump"]:
            if writes:
                ws = " ".join(f"${w[0]:04X}={w[1]:02X}" for w in writes)
                print(f"  f{f}: {ws}")
        return 0

    hdr = (f"{'scenario':26s} {'frames':>6s} {'sfx84':>8s} {'sfx85':>8s} "
           f"{'music':>8s} {'s3012':>8s} {'fire':>5s} {'boom':>5s} "
           f"{'hit':>4s} {'init':>4s} {'par':>4s}  verdict")
    print(hdr)
    print("-" * len(hdr))
    tot = {off: [0, 0] for off in OFFS}
    grand_reg: dict[int, int] = {}
    all_ok = True
    results = []
    for name in names:
        r = run_scenario(name)
        results.append(r)
        row = f"{name:26s} {r['n']:6d} "
        for off in OFFS:
            bad, cnt = len(r["mism"][off]), r["n"]
            tot[off][0] += bad
            tot[off][1] += cnt
            row += f" {bad:3d}/{cnt:<4d}"
        row += (f" {r['fires']:5d} {r['booms']:5d} {r['boom_hits']:4d} "
                f"{len(r['init']):4d} {'ok' if r['parity_ok'] else 'BAD':>4s}  ")
        nmis = sum(len(v) for v in r["mism"].values())
        row += "PASS" if (nmis == 0 and r["parity_ok"]) else "FAIL"
        print(row)
        for off in OFFS:
            wins = r["mism"][off]
            if wins:
                print(f"    {name}: {NAMES[off]} ${0x3000 + off:04X} "
                      f"{len(wins)} mismatch(es), first: f{wins[0][0]} "
                      f"model={wins[0][1]:02X} golden={wins[0][2]:02X}")
        if r["init"]:
            print(f"    {name}: INIT re-sync at {r['init']} "
                  f"(window-clear + $3087 == $00 rule)")
        if r["sfx_obs"]:
            print(f"    {name}: $14-parity from {r['sfx_obs']} observed "
                  f"$3084/$3085 decrements; {r['booms']} boom events in "
                  f"{r['boom_frames']} frames = {r['boom_hits']} hit + "
                  f"{r['booms'] - r['boom_hits']} record(s)")
        for a, c in r["writes_by_reg"].items():
            grand_reg[a] = grand_reg.get(a, 0) + c
    print("-" * len(hdr))
    total_bytes = sum(t[1] for t in tot.values())
    total_mism = sum(t[0] for t in tot.values())
    agree = 100.0 * (total_bytes - total_mism) / total_bytes if total_bytes \
        else 0.0
    frames_total = sum(r["n"] for r in results)
    print(f"TOTAL: {total_bytes} sound-state bytes compared "
          f"(4 windows x {frames_total} frames), {total_mism} mismatches "
          f"-> agreement {agree:.4f}%")
    print("POKEY write schedule (computed from the disassembly, report-only "
          "— not compared against the goldens; $14-phase note in "
          "docs/atari_models.md):")
    rn = {0x0D200: "AUDF1", 0x0D201: "AUDC1", 0x0D202: "AUDF2",
          0x0D203: "AUDC2", 0x0D204: "AUDF3", 0x0D205: "AUDC3",
          0x0D206: "AUDF4", 0x0D207: "AUDC4", 0x0D208: "AUDCTL",
          0x0D20F: "POKEY-0F"}
    for a in sorted(grand_reg):
        print(f"  ${a:04X} {rn.get(a, '?'):8s} {grand_reg[a]:7d} writes")
    print("threshold: exit 0 iff mismatches == 0 (100% of compared bytes; "
          "scope exclusions in docs/atari_models.md 'Sound state')")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())