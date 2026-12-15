"""Seawolf II — validate the spawn/progression model against the golden traces.

Host-only (Python, no emulator). For every scenario in tests/data/:

  1. reconstruct the per-frame ``blk`` ($3000-$30B2) and ``os`` ($04C0-$04CF)
     regions from the compact-diff format (same algorithm as
     tools/atari_trace.py ``region_history()``: record 0 carries the full
     region, later records carry ``{region: {offset: value}}`` deltas);
  2. initialise tools/spawn_model.SpawnModel from the frame-0 target bytes
     ($3045-$3062) and $30A5 (boot-time target initialisation predates the
     recording and is out of scope — documented);
  3. run the model frame by frame with the trace's own inputs ($04C6, $04CE,
     $3087 — note $3087 is read from the PREVIOUS frame's sample because the
     VBI timer block that decrements it runs AFTER the spawn phase), the
     console-hold VBI-skip windows derived from ``meta.input_timeline``, and
     an RNG driver that supplies exactly the $D20A read values the trace
     requires (minimal consistent assignment; see report notes);
  4. collision hits are injected via the model's ``hit_probe`` hook (the
     collision subsystem is a separate task; this validator only needs the
     injected events to keep the explosion lifecycle comparable);
  5. compare the model's $3045-$3062 image against the trace every frame.
     The window is split: RANGE_A $3045-$3059 (the three slots'
     occ/type/aux/e4e/dir/ctr/timer fields — this model's scope) is compared
     byte-exact; RANGE_B $305A-$3062 (explosion-record area, written by the
     shot/explosion subsystem: $305A+s/$3062+s with s = shot slot, see
     $0D02/$0D0E/$0D16 and the $133C/$133F blit clears) is report-only, with
     a hard zero-check in scenarios that never press fire.
     Prints a pass/fail table with mismatch counts, legality violations,
     secondary observations and descriptive cadence/rate statistics.

Exit code: 0 iff there are ZERO unexplained byte mismatches and ZERO legality
violations across all scenarios (threshold: 100% of compared bytes; residual
scope exclusions are printed, see docs/atari_models.md).

Deterministic: no randomness anywhere (the RNG driver is trace-derived).
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from spawn_model import SpawnModel, REGION_LEN, tables_from_image  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "tests", "data")

ALL_SCENARIOS = [
    "title_attract", "title_option", "title_select",
    "play_idle", "play_fire", "play_move", "p2_fire",
    "attract_timeout", "round_idle_expiry", "bonus_two_player_highscore",
    "start_during_play",
]

BLK_BASE = 0x3000
TGT_OFF = 0x45            # $3045 within blk
SPFLAG_OFF = 0xA5         # $30A5 within blk
TIMER_OFF = 0x87          # $3087 within blk
T307B_OFF = 0x7B          # $307B within blk

# Comparison split inside the $3045-$3062 window:
#   RANGE_A = offsets 0..20  ($3045-$3059): the three target slots'
#             occ/type/aux/e4e/dir/ctr/timer fields — the spawn/progression
#             state this model owns. Compared byte-exact; mismatches here are
#             validation failures.
#   RANGE_B = offsets 21..29 ($305A-$3062): explosion-record area. Corrected
#             layout [V-stat]: the collision playfield-explosion path writes
#             $305A+s / $3062+s / $306A+s / $3072+s where s is the SHOT SLOT
#             (Y is reloaded from $30AA at $0D02), i.e. four 8-byte field
#             arrays indexed by shot slot; the blit end-of-life path ($133C/
#             $133F) clears $305A+s / $3062+s for s=0..7. Owned by the
#             shot/explosion (collision) subsystem — report-only here, with a
#             hard zero-check in scenarios that never press fire.
RANGE_A = 21
RANGE_B = 9


# --------------------------------------------------------------------------
# trace reconstruction (mirrors atari_trace.py TraceRunner.region_history)
# --------------------------------------------------------------------------

def reconstruct(frames: list[dict], region: str) -> list[bytes]:
    out: list[bytes] = []
    cur: list[int] | None = None
    ln = 0
    for rec in frames:
        if "full" in rec:
            cur = list(rec["full"][region])
            ln = len(cur)
        elif region in rec and cur is not None:
            for k, v in rec[region].items():
                cur[int(k)] = v
        out.append(bytes(cur) if cur else bytes(ln))
    return out


def load_scenario(name: str):
    path = os.path.join(DATA, f"atari_trace_{name}.json")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------
# console-hold VBI-skip windows from the input timeline
# --------------------------------------------------------------------------

def console_skip_windows(timeline: list[dict]) -> set[int]:
    """Frames where the VBI simulation is skipped because a console key is
    held (the foreground parks in the $02FC=$0A release-wait loop, or — for
    START — the VBI early-exits at $09E5).

    Calibrated on the goldens [V-live]:
      SELECT/OPTION episode: frames [press_start+3 .. release_entry_start]
        inclusive (3-frame toggle latency before $02FC goes high; e.g.
        p2_fire select f0-23 held -> frozen f3..f24; title_option option
        f60-83 -> frozen f63..f84).
      START episode: frames [press_start .. release_entry_start-1] (the VBI
        reads START directly from $D01F with no latency and is normal again
        on the release frame; INIT churn on those frames is handled by the
        all-zero reset rule).
    """
    # cumulative frame spans of entries
    spans = []
    f = 0
    for e in timeline:
        spans.append((f, f + e["frames"], e.get("consol", "none"),
                      e.get("action", "")))
        f += e["frames"]

    skip: set[int] = set()
    i = 0
    while i < len(spans):
        start, end, consol, _ = spans[i]
        if consol == "none":
            i += 1
            continue
        # maximal run of same-consol entries
        j = i
        run_end = end
        while (j + 1 < len(spans) and spans[j + 1][2] == consol
               and spans[j + 1][3] != "release"):
            j += 1
            run_end = spans[j][1]
        # the release entry (if any) follows
        rel_start = run_end
        if j + 1 < len(spans) and spans[j + 1][3] == "release":
            rel_start = spans[j + 1][0]
        elif j + 1 < len(spans) and spans[j + 1][2] == "none":
            rel_start = spans[j + 1][0]
        if consol == "start":
            lo, hi = start, rel_start - 1          # inclusive both ends
        else:
            lo, hi = start + 3, rel_start         # latency 3, release incl.
        for f in range(lo, hi + 1):
            if f >= 0:
                skip.add(f)
        i = j + 1
    return skip


# --------------------------------------------------------------------------
# per-scenario validation
# --------------------------------------------------------------------------

class RngDriver:
    """Supplies the $D20A bytes the trace requires for one frame.

    The model calls gate_byte/type_byte/special_byte/sign_byte in its fixed
    order; the driver hands out the precomputed bytes and flags any deviation
    (a deviation means model and trace disagree — itself a validation signal).
    """

    def __init__(self, plan: list[int]):
        self.plan = plan          # bytes in call order for this frame
        self.pos = 0
        self.counts = {"gate": 0, "type": 0, "special": 0, "sign": 0}

    def _next(self, kind: str) -> int:
        if self.pos >= len(self.plan):
            raise RuntimeError(f"model requested more RNG reads than the "
                               f"trace allows ({kind})")
        b = self.plan[self.pos]
        self.pos += 1
        self.counts[kind] += 1
        return b

    def gate_byte(self) -> int:
        return self._next("gate")

    def type_byte(self) -> int:
        return self._next("type")

    def special_byte(self) -> int:
        return self._next("special")

    def sign_byte(self) -> int:
        return self._next("sign")

    # statics required by the model's protocol (unused here)
    gate_passes = staticmethod(lambda b: b >= 0xFC)
    type_accepts = staticmethod(lambda b: None if (b & 7) in (0, 7) else b & 7)
    special_bit_set = staticmethod(lambda b: bool(b & 0x80))
    sign_flip = staticmethod(lambda b: bool(b & 0x80))


def build_rng_plan(prev_occ, empty_for_spawn, spawn_map, dir_on_spawn):
    """Minimal consistent $D20A read sequence for one frame.

    prev_occ:        occupancy sampled the previous frame
    empty_for_spawn: per-slot bool — slot was empty when the spawn phase ran
                     (includes same-frame despawns and despawn+respawn)
    spawn_map:       {slot: type} for slots that spawned this frame
    dir_on_spawn:    {slot: dir byte} to derive the type-7 sign read
    Returns (plan_bytes, notes) or raises RuntimeError on inconsistency.
    """
    plan: list[int] = []
    notes = []
    for x in (2, 1, 0):
        if not empty_for_spawn[x]:
            continue
        if x in spawn_map:
            t = spawn_map[x]
            plan.append(0xFC)                      # S1 gate pass
            if x == 1:
                if t == 7:
                    plan.append(0x80)              # S3 special bit set
                    # S4 sign read derived from the observed dir byte
                    plan.append(0x80 if dir_on_spawn[x] == 0xFF else 0x00)
                else:
                    plan.append(0x00)              # S3 bit clear -> S2
                    plan.append(t)                 # S2 type
            else:
                plan.append(t)                     # S2 type (slots 0/2)
        else:
            plan.append(0x00)                      # S1 gate fail (minimal
            notes.append(f"slot {x}: gate-fail assignment (a gate-pass + "
                         f"type-reject would be observationally identical)")
    return plan, notes


def validate_scenario(name: str, verbose: bool = False) -> dict:
    d = load_scenario(name)
    frames = d["frames"]
    n = len(frames)
    blk = reconstruct(frames, "blk")
    osr = reconstruct(frames, "os")
    timeline = d["meta"].get("input_timeline", [])
    skip_windows = console_skip_windows(timeline)

    # ---- event pre-pass from the trace ----------------------------------
    spawn_map_by_frame: dict[int, dict[int, int]] = {}
    hit_by_frame: dict[int, set[int]] = {}
    dir_by_frame: dict[int, dict[int, int]] = {}
    spawn_frame_type7 = []
    for f in range(1, n):
        pb, cb = blk[f - 1], blk[f]
        p_occ = [pb[TGT_OFF + s] for s in range(3)]
        c_occ = [cb[TGT_OFF + s] for s in range(3)]
        p_typ = [pb[TGT_OFF + 3 + s] for s in range(3)]
        c_typ = [cb[TGT_OFF + 3 + s] for s in range(3)]
        c_dir = [cb[TGT_OFF + 12 + s] for s in range(3)]
        sm, hm = {}, set()
        for s in range(3):
            if p_occ[s] == 0 and c_occ[s] == 1:
                sm[s] = c_typ[s]
            elif p_occ[s] == 1 and c_occ[s] == 1 and c_typ[s] >= 8 \
                    and p_typ[s] < 8:
                hm.add(s)
            elif p_occ[s] == 1 and c_occ[s] == 1 and c_typ[s] != p_typ[s] \
                    and c_typ[s] < 8 and p_typ[s] < 8:
                # despawn+respawn inside one VBI (movement before spawn)
                sm[s] = c_typ[s]
        if sm:
            spawn_map_by_frame[f] = sm
            dir_by_frame[f] = {s: c_dir[s] for s in sm}
        if hm:
            hit_by_frame[f] = hm
        for s, t in sm.items():
            if t == 7:
                spawn_frame_type7.append((f, s))

    # ---- legality pre-checks (independent of the model) -----------------
    legality = []
    for f, (sm) in spawn_map_by_frame.items():
        if len(sm) > 1:
            legality.append(f"f{f}: {len(sm)} spawns in one VBI "
                            f"(max 1 at $0CBE)")
        mode = osr[f][6] if f < len(osr) else None
        timer_prev = blk[f - 1][TIMER_OFF] if f >= 1 else None
        for s, t in sm.items():
            if t == 7:
                if s != 1:
                    legality.append(f"f{f}: type 7 spawned in slot {s} "
                                    f"(special path is slot 1 only, $0C19)")
                if timer_prev is None or (timer_prev & 3) != 0:
                    legality.append(f"f{f}: type 7 in slot {s} but "
                                    f"$3087(prev)=${timer_prev:02X}, "
                                    f"(&3)!=0 ($0C38 gate)")
            elif not (1 <= t <= 6):
                legality.append(f"f{f}: slot {s} type {t} outside 1..6")
            if t == 7 and mode == 0:
                # secondary: $30A5 must read $20 on the spawn frame
                if f < len(blk) and blk[f][SPFLAG_OFF] != 0x20:
                    legality.append(f"f{f}: play-mode type 7 but $30A5="
                                    f"${blk[f][SPFLAG_OFF]:02X} != $20")

    # ---- run the model ---------------------------------------------------
    model = SpawnModel(rng=None, region=blk[0][TGT_OFF:TGT_OFF + REGION_LEN],
                       special=blk[0][SPFLAG_OFF])
    mismatches = []          # (frame, offset, model, trace)  RANGE_A only
    range_b_frames = []      # frames with any non-zero $305A-$3062 byte
    resets = []              # (frame, reason)
    spawn_seen = 0
    hit_injected = 0
    frozen_frames = 0
    rng_total = {"gate": 0, "type": 0, "special": 0, "sign": 0}
    attempts_empty_slot_vbis = 0
    cadence_changes = []     # frames where $307B changed (descriptive)
    # Fire evidence from the trace itself (the runner's input_timeline does
    # not always record fire — e.g. play_fire): shot lifetime bytes $3023-
    # $302A (blk 0x23-0x2A) and the reload lock $303F (blk 0x3F) can only be
    # non-zero if shots were fired. Combined with injected hits below.
    fire_evidence = any(any(blk[f][0x23:0x2B]) or blk[f][0x3F]
                        for f in range(n))

    for f in range(1, n):
        tb, pb = blk[f], blk[f - 1]
        trace_region = tb[TGT_OFF:TGT_OFF + REGION_LEN]

        # external block-clear detection (INIT_SHARED): trace window went all
        # zero while the model still has occupants -> reset (covers game
        # start, mid-game START restarts and attract re-init).
        if model.occupied() and all(b == 0 for b in trace_region):
            model.reset()
            resets.append((f, "external block clear (INIT)"))

        vbi_active = f not in skip_windows
        if not vbi_active:
            frozen_frames += 1

        # inputs: mode/level from the os region; $3087 from the PREVIOUS
        # frame's sample (the VBI timer block runs after the spawn phase)
        mode = osr[f][6] if f < len(osr) else 0
        level = osr[f][0xE] if f < len(osr) and len(osr[f]) > 0xE else 0
        timer_prev = pb[TIMER_OFF]

        # RNG plan for this frame
        sm = spawn_map_by_frame.get(f, {})
        empty_for_spawn = []
        for s in range(3):
            same_frame_respawn = (pb[TGT_OFF + s] == 1 and tb[TGT_OFF + s] == 1
                                  and tb[TGT_OFF + 3 + s] != pb[TGT_OFF + 3 + s]
                                  and tb[TGT_OFF + 3 + s] < 8
                                  and pb[TGT_OFF + 3 + s] < 8)
            despawned = pb[TGT_OFF + s] == 1 and tb[TGT_OFF + s] == 0
            empty_for_spawn.append(pb[TGT_OFF + s] == 0 or despawned
                                   or same_frame_respawn)
        if vbi_active:
            for s in range(3):
                if empty_for_spawn[s]:
                    attempts_empty_slot_vbis += 1
        plan, _notes = build_rng_plan(None, empty_for_spawn, sm,
                                      dir_by_frame.get(f, {}))
        model.rng = RngDriver(plan)

        hm = hit_by_frame.get(f, set())
        if hm:
            def probe(s, _hm=hm, _model=model):
                return s in _hm and _model.slots[s].type < 8
        else:
            def probe(s, _model=model):
                return False

        pred = model.step(mode=mode, level=level, timer_sec=timer_prev,
                          vbi_active=vbi_active, frame14=None, hit_probe=probe)

        # bookkeeping
        if sm:
            spawn_seen += len(sm)
        hit_injected += len(hm)
        for k in ("gate", "type", "special", "sign"):
            rng_total[k] += model.rng.counts[k]

        # compare: RANGE_A strict, RANGE_B report-only
        for i in range(RANGE_A):
            if pred[i] != trace_region[i]:
                mismatches.append((f, BLK_BASE + TGT_OFF + i, pred[i],
                                   trace_region[i]))
        if any(trace_region[RANGE_A:RANGE_A + RANGE_B]):
            range_b_frames.append(f)

        # cadence probe: $307B changes mark cadence-gate-pass frames
        # ($307B is only DEC'd inside the $0B36 block) — descriptive only.
        if tb[T307B_OFF] != pb[T307B_OFF]:
            cadence_changes.append(f)
    # RANGE_B hard rule: the explosion-record area must stay zero unless
    # shots were actually fired (trace-internal evidence + injected hits).
    if not (fire_evidence or hit_injected > 0) and range_b_frames:
        legality.append(f"RANGE_B ($305A-$3062) non-zero on {len(range_b_frames)}"
                        f" frames despite no fire evidence (first f{range_b_frames[0]})")

    result = {
        "scenario": name,
        "frames": n,
        "frames_compared": n - 1,
        "bytes_compared": (n - 1) * RANGE_A,
        "mismatches": mismatches,
        "range_b_frames": range_b_frames,
        "fire_evidence": fire_evidence,
        "spawns": spawn_seen,
        "hits_injected": hit_injected,
        "resets": resets,
        "frozen_frames": frozen_frames,
        "rng_reads": rng_total,
        "legality_violations": legality,
        "attempts": attempts_empty_slot_vbis,
        "cadence_change_frames": cadence_changes,
        "type7_spawns": spawn_frame_type7,
    }
    return result


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="all",
                    help="comma-separated scenario names or 'all'")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    names = ALL_SCENARIOS if args.scenario == "all" else \
        [s.strip() for s in args.scenario.split(",") if s.strip()]

    # table self-check against the extracted image
    ok = tables_from_image(os.path.join(DATA, "..", "..",
                                        "assets/atari/extracted/"
                                        "mem_0400_3BFF.bin"))
    print("table self-check ($15DD/$15E7/$15D4 vs image):",
          "OK" if ok else ("FAILED" if ok is False else
                           "skipped (image not found)"))
    print()

    hdr = (f"{'scenario':28s} {'frames':>6s} {'bytesA':>7s} {'mism':>5s} "
           f"{'spawn':>5s} {'hit':>4s} {'reset':>5s} {'frozen':>6s} "
           f"{'leg':>4s}  {'rangeB nz':>9s}  verdict")
    print(hdr)
    print("-" * (len(hdr) + 12))

    total_mism = 0
    total_legal = 0
    total_bytes = 0
    all_results = []
    for name in names:
        r = validate_scenario(name, args.verbose)
        all_results.append(r)
        nm = len(r["mismatches"])
        nv = len(r["legality_violations"])
        total_mism += nm
        total_legal += nv
        total_bytes += r["bytes_compared"]
        verdict = "PASS" if nm == 0 and nv == 0 else "FAIL"
        rb = (f"{len(r['range_b_frames'])}f" if r["range_b_frames"] else "-")
        print(f"{name:28s} {r['frames']:6d} {r['bytes_compared']:7d} "
              f"{nm:5d} {r['spawns']:5d} {r['hits_injected']:4d} "
              f"{len(r['resets']):5d} {r['frozen_frames']:6d} {nv:4d}  "
              f"{rb:>9s}  {verdict}")
        if nm:
            for (f, off, mv, tv) in r["mismatches"][:12]:
                print(f"    mismatch f{f} ${off:04X}: model={mv:02X} "
                      f"trace={tv:02X}")
            if nm > 12:
                print(f"    ... {nm - 12} more")
        if nv:
            for v in r["legality_violations"][:8]:
                print(f"    legality: {v}")
        if r["hits_injected"]:
            print(f"    (hits injected from trace: {r['hits_injected']} — "
                  f"collision subsystem events, explosion lifecycle validated)")
        if r["resets"]:
            for (f, why) in r["resets"][:4]:
                print(f"    reset f{f}: {why}")

    print("-" * (len(hdr) + 12))
    agree = 100.0 * (total_bytes - total_mism) / total_bytes if total_bytes else 0.0
    print(f"TOTAL: {total_bytes} RANGE_A bytes compared ($3045-$3059), "
          f"{total_mism} mismatches, {total_legal} violations "
          f"-> agreement {agree:.4f}%")
    print("RANGE_B ($305A-$3062, explosion-record area) is report-only: it "
          "belongs to the shot/explosion (collision) subsystem.")
    print("threshold: exit 0 iff mismatches == 0 and violations == 0 "
          "(100% of compared bytes; scope exclusions in docs/atari_models.md)")

    # descriptive extras (not pass/fail)
    print()
    print("descriptive statistics:")
    for r in all_results:
        exp_note = ""
        if r["attempts"]:
            per = r["spawns"] / r["attempts"]
            exp_note = (f"spawn/attempt={per:.4f} (model expects ~3/256=0.0117 "
                        f"for slots 0/2, less for slot 1)")
        cad = r["cadence_change_frames"]
        cad_note = ""
        if cad:
            iv = [cad[i + 1] - cad[i] for i in range(len(cad) - 1)]
            m4 = {}
            for x in iv:
                m4[x % 4] = m4.get(x % 4, 0) + 1
            cad_note = (f"$307B changes: {len(cad)}; intervals mod4={m4} "
                        f"(cadence-gate probe — see docs)")
        t7 = r["type7_spawns"]
        print(f"  {r['scenario']:28s} rng_reads={r['rng_reads']} "
              f"attempts={r['attempts']} {exp_note} {cad_note}"
              f"{'; type-7 spawns at ' + str(t7) if t7 else ''}")

    return 0 if (total_mism == 0 and total_legal == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())