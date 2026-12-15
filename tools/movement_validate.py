"""Seawolf II - validation of the movement/scroll/display-list model.

Runs `tools/movement_model.MovementModel` over the eleven golden traces in
`tests/data/atari_trace_*.json` and compares the model's predicted bytes with
the recorded ones, window by window:

  A  disp  $051F-$0562   display-list copy window (68 B/frame)
  B  blk   $3008-$3010   row scroll counters (9 B)
  C  blk   $302B-$3032   shot X = PMG position sources (8 B)
  D  blk   $303B-$303E   boat drift (4 B)
  E  blk   $308D-$308E   player X (2 B)
  F  blk   $307A/$307B   presentation flags (2 B; $30B0/$30B1 are consumed by
                         the foreground loop inside the same frame, so the
                         post-VBI samples always read 0)
  G  zp    $00CA-$00CD   title/bonus message pointers (4 B)
  H  blk   $3013-$301A   shot-life shadow copy (identity check, reported)
  I  dli   $15AC-$15B7   colour/palette source tables (static, checked)
  J  colt  $1F6A-$1F75   colour tables (static, checked)

Inputs the trace does not capture are derived from the trace itself and are
listed in the report: the joystick direction (from `meta.input_timeline`), the
OS frame counter `$14` (anchored on the first boat-drift frame), the target
slot events (spawn/hit/despawn, diffed between consecutive frames) and the
INIT re-initialisations (detected from the observed block/display-list state).

Exit status: 0 when every compared byte matches, 1 otherwise.
`--dump-display SCENARIO` prints/JSON-writes the per-frame DISPLAY MODEL STATE
(for the Stage 3 renderer) instead of validating.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from movement_model import (  # noqa: E402
    DL_WINDOW, MovementModel, STICK_CENTRE, STICK_LEFT, STICK_RIGHT,
)

ROOT = Path(__file__).resolve().parent.parent
TRACE_DIR = ROOT / "tests" / "data"
IMAGE = ROOT / "assets" / "atari" / "extracted" / "mem_0400_3BFF.bin"

SCENARIOS = ["title_attract", "title_option", "title_select", "play_idle",
             "play_fire", "play_move", "p2_fire", "attract_timeout",
             "round_idle_expiry", "bonus_two_player_highscore",
             "start_during_play"]

# region -> (base, length) as in tools/atari_trace.py
REGIONS = {"os": (0x04C0, 0x10), "blk": (0x3000, 0xB3), "disp": (0x0500, 0x100),
           "scr": (0x2500, 0xB00), "dli": (0x15AC, 0x0C), "colt": (0x1F6A, 0x0C),
           "zp": (0x004E, 0x80), "pmgmem": (0x3300, 0x500)}

IMAGE_BASE = 0x0400
DL_IDX = 0x1F             # index of $051F inside the disp region ($0500-based)
# image constants this validator checks against (docs/atari_models.md)
IMAGE_DLI = bytes.fromhex("949698980400949698980400")       # $15AC-$15B7
IMAGE_COLT = bytes.fromhex("2a2a2a2a24042a0036383a3c")      # $1F6A-$1F75
TEMPLATE_OFF = 0x12       # $2512 inside the scr region
BOAT_INIT = (0x40, 0x48, 0xC0, 0xC8)

WINDOWS = (
    ("A", "disp $051F-$0562", "disp", DL_IDX, DL_WINDOW),
    ("B", "blk $3008-$3010", "cnt", 0x08, 9),
    ("C", "blk $302B-$3032", "shotx", 0x2B, 8),
    ("D", "blk $303B-$303E", "boat", 0x3B, 4),
    ("E", "blk $308D-$308E", "px", 0x8D, 2),
    ("F", "blk $307A/$307B", "flags", 0x7A, 2),
    ("G", "zp $00CA-$00CD", "ptrs", 0x7C, 4),
)


# ------------------------------------------------------------------ loading ---

def reconstruct(frames: list, region: str) -> list:
    """Replay the diff-encoded trace into a per-frame bytes image."""
    out, cur, length = [], None, 0
    for r in frames:
        if "full" in r:
            cur = list(r["full"][region]); length = len(cur)
        elif region in r and cur is not None:
            for k, v in r[region].items():
                cur[int(k)] = v
        out.append(bytes(cur) if cur is not None else bytes(length))
    return out


def load_scenario(name: str) -> dict:
    doc = json.loads((TRACE_DIR / f"atari_trace_{name}.json").read_text(encoding="utf-8"))
    frames = doc["frames"]
    data = {r: reconstruct(frames, r) for r in REGIONS}
    return {"name": name, "doc": doc, "frames": frames, "data": data,
            "n": len(frames)}


def stick_byte(joy: str) -> int:
    """Map the trace's joystick label to the `$0278` shadow bit pattern.

    [V-live] the movement code (`$0E08`/`$0E18`) tests bit2 ("left possible")
    and bit3 ("right possible") and the live behaviour is 1 px/frame while a
    direction is held, so a held direction clears its bit and the centred
    position leaves both set."""
    return {"centre": STICK_CENTRE, "left": STICK_LEFT,
            "right": STICK_RIGHT}.get(joy, STICK_CENTRE)


def frame_inputs(doc: dict, n: int) -> list:
    """Expand `meta.input_timeline` into per-frame (joy0, joy1, fire)."""
    segs = doc.get("meta", {}).get("input_timeline", [])
    per = []
    for seg in segs:
        j1 = seg.get("joy1") or {}
        for _ in range(seg.get("frames", 1)):
            per.append((seg.get("joy", "centre"), j1.get("joy", "centre"),
                        bool(seg.get("fire")) or bool(j1.get("fire"))))
    while len(per) < n:
        per.append(per[-1] if per else ("centre", "centre", False))
    return per[:n]


# ------------------------------------------------------------------- model ---

def slot_state(blk: bytes, slot: int) -> dict:
    return dict(occ=blk[0x45 + slot], type=blk[0x48 + slot],
                dir=blk[0x51 + slot], aux=blk[0x4B + slot],
                e4e=blk[0x4E + slot], ctr=blk[0x54 + slot],
                timer=blk[0x57 + slot])


def derive_events(prev: bytes, cur: bytes):
    """Spawn / hit / despawn / fire / expire events between two frames."""
    events = []
    for s in range(3):
        o0, o1 = prev[0x45 + s], cur[0x45 + s]
        t0, t1 = prev[0x48 + s], cur[0x48 + s]
        if o0 == 0 and o1 != 0:
            # type/direction/e4e come from the spawn RNG ($139E, $15DD/$15E7):
            # the trace records them, the model only decides the DL/counter effect
            events.append(("spawn", s, cur[0x48 + s], cur[0x51 + s],
                           cur[0x4E + s]))
        elif t0 != 8 and t1 == 8 and o1 != 0:
            events.append(("hit", s))
        elif o0 != 0 and o1 == 0 and t0 >= 8:
            events.append(("despawn_dl", s))
    for s in range(8):
        if prev[0x23 + s] == 0 and cur[0x23 + s] != 0:
            events.append(("fire", 0 if s < 4 else 1, s))
        elif prev[0x23 + s] != 0 and cur[0x23 + s] == 0:
            events.append(("expire", s))
    return events


def cleared_block(blk: bytes) -> bool:
    """The block state `$0628` leaves after clearing `$3000-$30FF`."""
    return (blk[0x08:0x0E] == b"\x00" * 6
            and blk[0x2B:0x33] == b"\x00" * 8
            and tuple(blk[0x3B:0x3F]) == BOAT_INIT
            and blk[0x7B] == 0x9F)


def post_init_signature(blk: bytes, disp: bytes, template: bytes) -> bool:
    """The state right after an INIT: cleared block, boat/player reset and the
    display list re-copied from `$2512`."""
    return cleared_block(blk) and \
        disp[DL_IDX:DL_IDX + DL_WINDOW] == template[:DL_WINDOW]


def build_model(name: str):
    sc = load_scenario(name)
    data, n = sc["data"], sc["n"]
    image = IMAGE.read_bytes() if IMAGE.exists() else b""
    off = 0x2512 - IMAGE_BASE
    template = image[off:off + 0x50]
    if len(template) < 0x50:                # fall back to the trace's scr
        template = data["scr"][0][TEMPLATE_OFF:TEMPLATE_OFF + 0x50]

    blk = data["blk"]
    # $14 anchor: the first frame whose boat bytes match the drift pattern
    # (INC/INC/DEC/DEC), i.e. the first frame where $14 & $FF == 0.
    anchor = None
    for f in range(1, n):
        d = tuple((blk[f][0x3B + i] - blk[f - 1][0x3B + i]) % 256 for i in range(4))
        if d == (1, 1, 255, 255):
            anchor = f
            break
    drift = [f for f in range(1, n)
             if tuple((blk[f][0x3B + i] - blk[f - 1][0x3B + i]) % 256
                      for i in range(4)) == (1, 1, 255, 255)]

    # INIT frames: post-INIT frames (resync) and the frame before each
    model = MovementModel(template, data["disp"][0][DL_IDX:DL_IDX + DL_WINDOW],
                          slots=[slot_state(blk[0], s) for s in range(3)])
    model.cnt = list(blk[0][0x08:0x11])
    model.boat = list(blk[0][0x3B:0x3F])
    model.px = list(blk[0][0x8D:0x8F])
    model.t307a = blk[0][0x7A]
    model.t307b = blk[0][0x7B]
    model.t30b0 = blk[0][0xB0]
    model.t30b1 = blk[0][0xB1]
    model.ptrs = [data["zp"][0][0x7C + i] for i in range(4)]
    model.shotx = list(blk[0][0x2B:0x33])
    model.t30a5 = blk[0][0xA5]

    resync, boundary = [], set()
    for f in range(1, n):
        is_resync = (post_init_signature(blk[f], data["disp"][f], template)
                     and not post_init_signature(blk[f - 1],
                                                 data["disp"][f - 1], template))
        if is_resync:
            resync.append(f)
            boundary.add(f - 1)          # the frame the INIT started in
    return sc, model, anchor, drift, resync, boundary, template


# ---------------------------------------------------------------- validating ---

def run_timeline(name: str, rep: dict):
    """Drive the movement model over one trace and compare it with the trace.

    Yields one record per frame.  `kind` is
      * ``"stall"``    - the recorded block is byte-identical to the previous
                         frame, so the deferred VBI produced no state change
                         (menu pause); the model is not advanced and the frame
                         is not compared;
      * ``"resync"``   - an INIT re-initialisation; the model is reset from the
                         `$2512` template and the frame is not compared;
      * ``"boundary"`` - an INIT boundary frame; stepped but not compared;
      * ``"compare"``  - compared against the recorded bytes.

    `rep` receives every exclusion and mismatch count, so the caller only has
    to consume the generator and read `rep` afterwards.
    """
    sc, model, anchor, drift, resync, boundary, template = build_model(name)
    data, n = sc["data"], sc["n"]
    inputs = frame_inputs(sc["doc"], n)
    blk = data["blk"]
    resync_set = set(resync)
    rep.update(scenario=name, frames=n, anchor=anchor, drift=drift,
               resync=resync, boundary=sorted(boundary), excluded_cadence=[],
               stalled=[], mismatch={w[0]: 0 for w in WINDOWS}, examples={},
               compared=0, shadow_ok=0, shadow_bad=0,
               dli_table=data["dli"][0], colt_table=data["colt"][0],
               tables_ok=(data["dli"][0] == IMAGE_DLI
                          and data["colt"][0] == IMAGE_COLT))

    epoch_pending = True          # first cadence beat of a play epoch
    for f in range(1, n):
        prev, cur = blk[f - 1], blk[f]
        if cur == prev:
            rep["stalled"].append(f)
            yield {"frame": f, "kind": "stall"}
            continue
        osr = data["os"][f]
        mode, level, player = osr[6], osr[0x0E], osr[7]
        joy0, joy1, _fire = inputs[f]
        sticks = [stick_byte(joy0), stick_byte(joy1)]
        t14 = (f - anchor) % 256 if anchor is not None else 0
        gate = mode == 0 and (t14 & (3 if level == 0 else 7)) == 0
        skip = False
        if gate and epoch_pending:
            skip = True                    # documented exclusion (see report)
            epoch_pending = False
            rep["excluded_cadence"].append(f)
        elif mode != 0:
            epoch_pending = True

        events = derive_events(prev, cur)
        if f in resync_set:
            model.do_init()
            yield {"frame": f, "kind": "resync", "mode": mode, "level": level,
                   "player": player, "model": model}
            continue
        pred = model.step(mode=mode, level=level, player=player, sticks=sticks,
                          events=events, t14=t14, t30a5=prev[0xA5],
                          t30a6=cur[0xA6], t30a8=cur[0xA8],
                          scr2500=data["scr"][f][0x00:0x12],
                          skip_presentation=skip,
                          mode_prev=data["os"][f - 1][6],
                          vbi_early_exit=(cur[0x01] - prev[0x01]) & 0xFF != 0)
        observed = {
            "disp": data["disp"][f][DL_IDX:DL_IDX + DL_WINDOW],
            "cnt": data["blk"][f][0x08:0x11],
            "shotx": data["blk"][f][0x2B:0x33],
            "boat": data["blk"][f][0x3B:0x3F],
            "px": data["blk"][f][0x8D:0x8F],
            "flags": (data["blk"][f][0x7A], data["blk"][f][0x7B]),
            "ptrs": data["zp"][f][0x7C:0x80],
        }
        rec = {"frame": f, "mode": mode, "level": level, "player": player,
               "model": model, "pred": pred, "obs": observed}
        if f in boundary:
            rec["kind"] = "boundary"
            yield rec
            continue
        rec["kind"] = "compare"
        rep["compared"] += 1
        for tag, _label, key, _off, _len in WINDOWS:
            got, want = pred[key], observed[key]
            if not isinstance(got, (bytes, bytearray)):
                got = bytes(bytearray(got))
            if not isinstance(want, (bytes, bytearray)):
                want = bytes(bytearray(want))
            if key == "flags":
                got = got[:2]      # $30B0/$30B1 are consumed by the foreground
            if got != want:
                rep["mismatch"][tag] += 1
                ex = rep["examples"].setdefault(tag, [])
                if len(ex) < 8:
                    ex.append((f, got.hex(), want.hex()))
        # $3013-$301A is the one-frame-delayed copy of $3023-$302A written by
        # the $0A8C ship-graphics block; checked here only as a cross-check.
        if cur[0x13:0x1B] == prev[0x23:0x2B]:
            rep["shadow_ok"] += 1
        else:
            rep["shadow_bad"] += 1
        yield rec


def run_scenario(name: str) -> dict:
    """Validate one scenario; returns the report dict filled by `run_timeline`."""
    rep: dict = {}
    for _ in run_timeline(name, rep):
        pass
    return rep


# ------------------------------------------------------------------ display ---

def _row_table(model) -> list:
    """Static per-row geometry: screen row, DL address, mode kind, CHBASE and
    the `$3008+n` counter the row's HSCROL takes (`hscrol_idx`, null when the
    row has no HSCROL)."""
    return [{"row": e["row"], "dl": f"${e['dl_addr']:04X}", "kind": e["kind"],
             "chbase": f"${e['chbase']:02X}", "hscrol_idx": e["hscrol_idx"]}
            for e in model.display_state()]


def _frame_record(rec: dict) -> dict:
    """One frame of DISPLAY MODEL STATE: for every row with an HSCROL counter
    (the 16 rows of the 8 row-pairs) its LMS pointer and fine counter, in
    `row_table` order."""
    state = [e for e in rec["model"].display_state() if e["hscrol_idx"] is not None]
    return {"f": rec["frame"], "m": rec["mode"], "l": rec["level"],
            "p": rec["player"],
            "x": [e["lms_ptr"] for e in state],
            "c": [e["hscrol"] for e in state]}


def _dump_one(name: str) -> dict:
    """DISPLAY MODEL STATE for one trace: {row_table, frames}."""
    rep: dict = {}
    rows, table = [], []
    for rec in run_timeline(name, rep):
        if rec["kind"] == "stall":
            continue                    # nothing moved: no state change to show
        if not table:
            table = _row_table(rec["model"])
        rows.append(_frame_record(rec))
    return {"scenario": name, "frames_compared": rep.get("compared", 0),
            "row_table": table, "frames": rows}


def dump_display(name: str, out_path: str | None, frames: int = 0) -> None:
    """Write the per-frame DISPLAY MODEL STATE for one trace (Stage 3 input)."""
    doc = _dump_one(name)
    if frames:
        doc["frames"] = doc["frames"][:frames]
    text = json.dumps(doc, separators=(",", ":"))
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
        print(f"wrote {out_path} ({len(doc['frames'])} frames, {len(text)} bytes)")
    else:
        print(text)


def dump_all(out_path: str | None) -> None:
    """Write the DISPLAY MODEL STATE for all eleven goldens into one file."""
    docs = [_dump_one(n) for n in SCENARIOS]
    text = json.dumps({"note": "per-frame DISPLAY MODEL STATE; see "
                               "docs/atari_models.md", "scenarios": docs},
                      separators=(",", ":"))
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
        print(f"wrote {out_path} "
              f"({sum(len(d['frames']) for d in docs)} frames, {len(text)} bytes)")
    else:
        print(text)


# --------------------------------------------------------------------- main ---

def sh_ratio(r: dict) -> str:
    """`$3013+s` mirror rate (informational - not a compared window)."""
    n = r["shadow_ok"] + r["shadow_bad"]
    return f"{r['shadow_ok']}/{n}" if n else "n/a"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validate the movement/scroll model")
    ap.add_argument("--scenario", action="append", default=None)
    ap.add_argument("--dump-display", metavar="SCENARIO", default=None)
    ap.add_argument("--dump-all", action="store_true",
                    help="write the DISPLAY MODEL STATE for all eleven traces")
    ap.add_argument("--out", default=None, help="output path for the dump modes")
    ap.add_argument("--frames", type=int, default=0,
                    help="with --dump-display: cap the frames (0 = all)")
    args = ap.parse_args(argv)

    if args.dump_display:
        dump_display(args.dump_display, args.out, args.frames)
        return 0
    if args.dump_all:
        dump_all(args.out)
        return 0

    names = args.scenario or SCENARIOS
    reps = [run_scenario(n) for n in names]

    print("Seawolf II - movement / row-scroll / display-list model validation")
    print("model : tools/movement_model.py")
    print("traces: tests/data/atari_trace_*.json (11 goldens)")
    print("=" * 118)
    head = f"{'scenario':26} {'frames':>6} {'cmp':>6} " + " ".join(
        f"{t}:{lbl.split()[1]:>9}" for t, lbl, *_ in WINDOWS)
    print(head + f" {'resync':>6} {'excl':>5} {'stall':>5} {'3013lag':>9}")
    total_mm = 0
    for r in reps:
        cells = " ".join(f"{r['mismatch'][t]:>11}" for t, *_ in WINDOWS)
        sh = f"{r['shadow_ok']}/{r['compared']}"
        print(f"{r['scenario']:26} {r['frames']:>6} {r['compared']:>6} {cells} "
              f"{len(r['resync']):>6} {len(r['excluded_cadence']):>5} "
              f"{len(r['stalled']):>5} {sh:>9}")
        total_mm += sum(r["mismatch"].values())
        if not r["tables_ok"]:
            total_mm += 1
    print("-" * 118)
    print("Excluded from the comparison (each with its reason):")
    print("  * $30B0/$30B1 - set by the presentation block ($0BFD/$0BFF) but "
          "consumed and cleared by the")
    print("    foreground loop inside the same frame, so every post-VBI sample "
          "reads 0; only $307A/$307B")
    print("    are compared (window F).")
    print("  * $3011-$3015 (the tail of the task's $3008-$3015 window) - written by the "
          "ship-graphics block")
    print("    $0A8C-$0AD5 as a one-frame-delayed copy of $3023-$3027 "
          "($3013,X <- $3023,X of the previous frame);")
    print("    not movement state, and already modelled by tools/collision_model.py.")
    print("  * the first cadence beat of each play epoch - the game does not run "
          "the presentation block")
    print("    on the first beat after a mode change (listed per scenario below).")
    print("  * frames whose recorded block is byte-identical to the previous one "
          "(the deferred VBI did")
    print("    not run, e.g. the OPTION/SELECT menu pause).")
    print("  * INIT boundary frames and the frames around a re-initialisation "
          "(listed per scenario).")
    print("-" * 118)
    for r in reps:
        if r["resync"]:
            print(f"  {r['scenario']}: INIT re-sync frames {r['resync']}"
                  f" (model re-initialised from the `$2512` template)")
        if r["boundary"]:
            print(f"  {r['scenario']}: INIT boundary frames not compared {r['boundary']}")
        if r["stalled"]:
            g = []
            for f in r["stalled"]:
                if g and f == g[-1][-1] + 1:
                    g[-1].append(f)
                else:
                    g.append([f])
            print(f"  {r['scenario']}: stalled frames (block unchanged, VBI no-op / "
                  f"menu pause) not stepped or compared: "
                  + ", ".join(f"{x[0]}-{x[-1]}" if len(x) > 1 else str(x[0]) for x in g))
        if r["excluded_cadence"]:
            print(f"  {r['scenario']}: first cadence beat of each play epoch not "
                  f"executed by the game: {r['excluded_cadence'][:8]}")
        if r["anchor"] is not None:
            d = r["drift"]
            print(f"  {r['scenario']}: $14 anchor (first drift frame) {r['anchor']}; "
                  f"drift frames {d[:5]}{'...' if len(d) > 5 else ''} "
                  f"(spacing 256: "
                  f"{'ok' if all(b - a == 256 for a, b in zip(d, d[1:])) else 'NOT ok'})")
        for tag, ex in r["examples"].items():
            print(f"  {r['scenario']} window {tag}: " +
                  "; ".join(f"f{f} got={g} want={w}" for f, g, w in ex))
        print(f"  {r['scenario']}: $3013+s == previous frame's $3023+s on "
              f"{sh_ratio(r)} (cross-check only); static tables $15AC/$1F6A "
              f"{'match' if r['tables_ok'] else 'DIFFER'} the extracted image")
    print("-" * 118)
    per_frame = sum(w[4] for w in WINDOWS)
    frames_cmp = sum(r["compared"] for r in reps)
    print(f"frames compared: {frames_cmp} x {per_frame} window bytes = "
          f"{frames_cmp * per_frame} bytes")
    print(f"total byte mismatches: {total_mm}")
    ok = total_mm == 0
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())