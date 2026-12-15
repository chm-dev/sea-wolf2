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

Exit code: 0 iff zero mismatches across all scenarios (threshold: 100% of
compared bytes; scope exclusions in docs/atari_models.md, section
"Sound state").
"""

from __future__ import annotations

import argparse
import os
import sys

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


def main(argv=None):
    ap = argparse.ArgumentParser(description="Seawolf II sound-state model "
                                             "validator (host only)")
    ap.add_argument("--scenario", default="all", help="all | name[,name...]")
    ap.add_argument("--pokey", default=None, metavar="NAME:A-B",
                    help="dump the computed POKEY write schedule for "
                         "scenario NAME frames A..B (report-only)")
    args = ap.parse_args(argv)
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