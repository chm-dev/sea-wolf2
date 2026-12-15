"""Seawolf II — validate the round/mode/timer flow model against the goldens.

Host-only (Python, no emulator).  For every scenario in tests/data/:

  1. reconstruct the per-frame ``os`` ($04C0-$04CF), ``blk`` ($3000-$30B2),
     ``scr`` ($2500-$2FFF) and ``zp`` ($004E-$00CD) regions from the
     compact-diff format (same algorithm as atari_trace.py region_history());
  2. extract the cross-model events the flow model needs:
       * collision hits (frame, shot slot, target type before the hit) from
         the target occ/type transitions — the same derivation 4a/4b used;
       * the console-input episodes from ``meta.input_timeline`` (START held
         ranges; SELECT/OPTION press/release spans) plus signature-detected
         extra START episodes the timeline does not record (the second START
         of start_during_play and of bonus_two_player_highscore);
       * the $CA-$CD presentation-pointer set frames (the $307B cadence is
         owned by 4c; the value by $04CE);
  3. initialise tools/flow_model.FlowModel from the frame-0 image (the same
     initialise-from-frame-0 convention as 4a/4b/4c — boot-time state before
     frame 0 is out of scope) and drive it frame by frame with those events;
  4. compare the flow windows on every frame that is not inside a detected
     INIT-episode exclusion:
       os   $04C0-$04CF          (16 B: scores, $04C6, $04C7, best, $04CB,
                                  $04CC-$04CD, $04CE, $04CF)
       blk  $3087-$3089, $30A6, $30A8-$30A9, $30AE-$30AF   (8 B hard)
       scr  message row $26C6-$26DF (26 B), rank row $2EB8-$2EBF (8 B),
            title row $2ED6-$2EDD (8 B)
       zp   $CA-$CD              (4 B)
     Report-only inside the same $3084-$30B2 span (other subsystems):
     $3084/$3085 (SFX, 4b/4e), $308A-$308C/$308F-$3094/$309D-$30A4/$30A7
     (zero-checked), $308D/$308E (4c owns motion; INIT value checked at the
     episode resync), $3095-$309C (hardware latch input, 4b), $30A5 (4a
     banner), $30AA-$30AD (VBI scratch), $30B0/$30B1 (zero-invariant),
     $30B2 (music step, 4e).
  5. legality checks independent of the model comparison (hit/row-change
     frames must be full-VBI frames; timeout resets must all be explained;
     $04CB/$04CF/$30B0/$30B1 invariants; report-only zero ranges).

Calibration inputs pinned by the goldens (documented, not guessed):
  * ``timer_first_inc`` — the first $3088 increment frame after each INIT
    re-arm, taken from the golden (the disassembly fixes the 60-frame period
    and the wrap/BCD semantics, but the absolute phase carries the documented
    ±1 first-boot jitter class, docs/atari_traces.md §6/§8.1);
  * ``fg_check_phase`` — the phase of the 3-frame attract foreground-check
    cadence, searched over {0,1,2} and required to reproduce the single
    observed attract re-init frame (attract_timeout f3554).

Exit code: 0 iff zero mismatches and zero legality violations across all
scenarios.  Deterministic: no randomness, no emulator, no network.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flow_model import FlowModel, tables_from_image  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "tests", "data")

ALL_SCENARIOS = [
    "title_attract", "title_option", "title_select",
    "play_idle", "play_fire", "play_move", "p2_fire",
    "attract_timeout", "round_idle_expiry", "bonus_two_player_highscore",
    "start_during_play",
]

# ---- window geometry -------------------------------------------------------
OS_LEN = 16                       # $04C0-$04CF
BLK_HARD_OFFS = (0x87, 0x88, 0x89, 0xA6, 0xA8, 0xA9, 0xAE, 0xAF)
BLK_ZERO_RANGES = ((0x8A, 0x8D), (0x8F, 0x93), (0x9D, 0xA5), (0xA7, 0xA8))
# ($3093/$3094 = fire-path scratch, $3095-$309C = collision latch input,
#  $30A5 = type-7 banner timer, $30A6+ = flow-owned — none zero-checked)
SCR_MSG = (0x1C6, 26)            # $26C6-$26DF
SCR_RANK = (0x9B8, 8)            # $2EB8-$2EBF
SCR_TITLE = (0x9D6, 8)           # $2ED6-$2EDD
ZP_PTRS = (0x7C, 4)              # $CA-$CD inside the zp region (base $004E)
HARD_BYTES_PER_FRAME = (OS_LEN + len(BLK_HARD_OFFS) + SCR_MSG[1]
                        + SCR_RANK[1] + SCR_TITLE[1] + ZP_PTRS[1])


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
# event extraction
# --------------------------------------------------------------------------

def timeline_segments(timeline: list[dict]):
    """[(start, end_inclusive, consol, action), ...] over frame indices."""
    segs = []
    f = 0
    for e in timeline:
        n = e["frames"]
        segs.append((f, f + n - 1, e.get("consol", "none"), e.get("action", "")))
        f += n
    return segs


def console_episodes(segs):
    """(select/option spans, start spans); each span = (press_start,
    release_start): the key is physically down from press_start to
    release_start-1."""
    so, st = [], []
    i = 0
    while i < len(segs):
        start, end, consol, _action = segs[i]
        if consol == "none":
            i += 1
            continue
        j = i
        while (j + 1 < len(segs) and segs[j + 1][2] == consol
               and segs[j + 1][3] != "release"):
            j += 1
        rel = segs[j + 1][0] if j + 1 < len(segs) else segs[j][1] + 1
        (st if consol == "start" else so).append((start, rel))
        i = j + 1
    return so, st


def hit_events(blk):
    """{frame: [(shot_slot, target_type_before), ...]} for every target hit.

    Target detection is the 4a/4b field-major derivation: occ byte $3045+slot
    stays 1 while the type byte $3048+slot goes <8 -> >=8 (hit animation).
    The shot that made the hit — and with it the scoring player (shot slot
    >> 2) — is read off the shot bytes, not the score: the scan consumes the
    hit shot's life ($3023+slot -> 0, $0D6D) and X ($302B+slot -> 0, $0D6A)
    in the same frame, while decay clears life only and firing re-sets X.
    So the consumed slot is the one with life==0, X==0 now, X!=0 and
    life!=0 one frame earlier.  An ambiguous frame is reported as a legality
    violation (none occurs in the eleven goldens: every one of the 48 hits
    has exactly one consumed slot).
    """
    hits: dict[int, list] = {}
    ambiguous: list[str] = []
    for f in range(1, len(blk)):
        pb, cb = blk[f - 1], blk[f]
        for s in range(3):
            if (pb[0x45 + s] == 1 and cb[0x45 + s] == 1
                    and pb[0x48 + s] < 8 <= cb[0x48 + s]):
                cand = [sl for sl in range(8)
                        if cb[0x23 + sl] == 0 and cb[0x2B + sl] == 0
                        and pb[0x2B + sl] != 0 and pb[0x23 + sl] != 0]
                if len(cand) == 1:
                    hits.setdefault(f, []).append((cand[0], pb[0x48 + s]))
                else:
                    ambiguous.append(
                        f"f{f} target-slot {s}: {len(cand)} consumed-shot "
                        f"candidates {cand}")
                    if cand:
                        hits.setdefault(f, []).append((cand[0], pb[0x48 + s]))
    if ambiguous:
        raise ValueError("ambiguous hit attribution: " + "; ".join(ambiguous))
    return hits


def ptr_change_frames(zp):
    frames = []
    prev = None
    for f in range(len(zp)):
        cur = bytes(zp[f][ZP_PTRS[0]:ZP_PTRS[0] + ZP_PTRS[1]])
        if prev is not None and cur != prev:
            frames.append(f)
        prev = cur
    return frames


def signature_frames(blk, osr):
    """Frames showing an INIT in progress / just fired: $3000==0 (only INIT
    writes that), $3001!=0 (a VBI START press not yet consumed), or
    $3087==0 while mode==0 (mid block-clear, play context).  The $308D/E
    bytes are deliberately NOT part of the signature: the stick moves $308D
    in play_move, and every INIT episode is in any case covered frame-wide
    by [episode start .. first-clean-count-frame)."""
    sig = set()
    for f in range(len(blk)):
        if (blk[f][0x00] == 0 or blk[f][0x01] != 0
                or (blk[f][0x87] == 0 and osr[f][6] == 0)):
            sig.add(f)
    return sig


def cluster(sig: set[int], gap: int = 2):
    """Maximal runs of signature frames; gaps <= gap are bridged."""
    if not sig:
        return []
    fr = sorted(sig)
    out = [[fr[0]]]
    for f in fr[1:]:
        if f - out[-1][-1] <= gap + 1:
            out[-1].append(f)
        else:
            out.append([f])
    return out


def clean_count_frame(blk, osr, f0, fmax):
    """First frame >= f0 that looks like clean post-INIT counting:
    $3000==1, $3087!=0, $3088>0, mode==0.  None if never found."""
    for f in range(f0, fmax):
        if (blk[f][0x00] == 1 and blk[f][0x87] != 0 and blk[f][0x88] > 0
                and osr[f][6] == 0):
            return f
    return None


# --------------------------------------------------------------------------
# model run
# --------------------------------------------------------------------------

def run_model(seed, n, arm_frames, hits, hold_bail, start_seen,
              toggle_frame, ptr_frames, phase):
    m = FlowModel(seed)
    m.fg_check_phase = phase
    snaps = {}
    armed = set()
    for f in range(n):
        if f in arm_frames:
            m.timer_first_inc = f
            armed.add(f)
        vbi_full = (f not in hold_bail) and (f not in start_seen)
        snaps[f] = m.step(vbi_full=vbi_full,
                          start_seen=(f in start_seen),
                          hits=hits.get(f, ()),
                          console_edge=toggle_frame.get(f),
                          ptr_set=(f in ptr_frames))
    return m, snaps, armed


# --------------------------------------------------------------------------
# per-scenario validation
# --------------------------------------------------------------------------

def validate_scenario(name: str) -> dict:
    d = load_scenario(name)
    frames = d["frames"]
    n = len(frames)
    osr = reconstruct(frames, "os")
    blk = reconstruct(frames, "blk")
    scr = reconstruct(frames, "scr")
    zp = reconstruct(frames, "zp")
    segs = timeline_segments(d["meta"].get("input_timeline", []))

    legality: list[str] = []

    # ---- events ------------------------------------------------------------
    hits = hit_events(blk)
    ptr_frames = set(ptr_change_frames(zp))
    sig = signature_frames(blk, osr)
    clusters = cluster(sig)
    so_spans, st_spans = console_episodes(segs)

    # ---- INIT episodes ------------------------------------------------------
    # candidate start frames: timeline START press frames, plus signature
    # clusters that are not covered by a timeline span (mode-0 context).
    candidates: list[int] = [p for (p, _r) in st_spans]
    for cl in clusters:
        c0 = cl[0]
        if any(p - 2 <= c0 <= r + 1 for (p, r) in st_spans):
            continue                       # covered by a timeline START span
        if osr[c0][6] == 0:
            # extra START episode: walk back over a 1->0 mode transition
            s = c0
            for t in range(c0, max(c0 - 5, 0), -1):
                if t > 0 and osr[t][6] == 0 and osr[t - 1][6] == 1:
                    s = t
                    break
            candidates.append(s)
    candidates = sorted(set(candidates))

    episodes = []            # (kind, start, end_exclusive, f_count)
    for s in candidates:
        fc = clean_count_frame(blk, osr, s, n)
        if fc is None or fc <= s:
            legality.append(f"no clean count frame for START episode f{s}")
            episodes.append(("start", s, s + 1, None))
            continue
        episodes.append(("start", s, fc, fc))
    # attract re-init clusters (signature clusters with mode 1, not covered)
    for cl in clusters:
        c0, c1 = cl[0], cl[-1]
        if any(p - 2 <= c0 <= r + 1 for (p, r) in st_spans):
            continue
        if osr[c0][6] == 1:
            episodes.append(("attract_reinit", c0, c1 + 1, None))
    episodes.sort(key=lambda e: (e[1], e[2]))
    merged = []
    for ep in episodes:
        if merged and ep[1] <= merged[-1][2]:
            prev = merged[-1]
            merged[-1] = (prev[0], prev[1], max(prev[2], ep[2]),
                          prev[3] if prev[3] is not None else ep[3])
        else:
            merged.append(ep)
    episodes = merged

    excluded: set[int] = set()
    for (_k, s, e, _fc) in episodes:
        excluded.update(range(s, e))

    # select/option hold-exit windows and toggle edges
    hold_bail: set[int] = set()
    toggle_frame: dict[int, str] = {}
    for (p, r) in so_spans:
        for f in range(p + 2, r + 1):        # [press+2 .. release] inclusive
            hold_bail.add(f)
        if p + 1 < n:
            toggle_frame[p + 1] = _consol_of(segs, p)   # "select"/"option"

    start_seen: set[int] = set()
    for (_k, s, e, _fc) in episodes:
        if _k == "start":
            start_seen.update(range(s, e))   # held frames [s .. fc-1]

    # ---- model run (phase calibration for the attract re-init) -------------
    arm_frames = set(fc for (_k, _s, _e, fc) in episodes
                     if _k == "start" and fc is not None)
    seed = {
        "mode": osr[0][6], "player": osr[0][7], "level": osr[0][14],
        "scores": list(osr[0][0:6]), "best": list(osr[0][8:11]),
        # The model's step() runs the VBI timeout countdown BEFORE emitting
        # the frame's sample, so the seed is the frame-(-1) state: golden
        # f0 tout + 1 (step(0)'s countdown lands exactly on golden f0; for
        # tout==0 the decrement is a no-op and the seed 1 also lands on 0).
        "tout": ((osr[0][12] | (osr[0][13] << 8)) + 1) & 0xFFFF,
        "cb": osr[0][11], "cf": osr[0][15],
        "t3087": blk[0][0x87], "t3088": blk[0][0x88], "t3089": blk[0][0x89],
        "t30a6": blk[0][0xA6], "qual": [blk[0][0xA8], blk[0][0xA9]],
        "thr": [blk[0][0xAE], blk[0][0xAF]],
        "px": [blk[0][0x8D], blk[0][0x8E]],
        "msg": scr[0][SCR_MSG[0]:SCR_MSG[0] + SCR_MSG[1]],
        "rank": scr[0][SCR_RANK[0]:SCR_RANK[0] + SCR_RANK[1]],
        "title": scr[0][SCR_TITLE[0]:SCR_TITLE[0] + SCR_TITLE[1]],
        "ptrs": zp[0][ZP_PTRS[0]:ZP_PTRS[0] + ZP_PTRS[1]],
    }

    reinit_clusters = [cl for cl in clusters if osr[cl[0]][6] == 1]
    expected_fire = reinit_clusters[0][0] if reinit_clusters else None

    def fire_frames(model) -> list[int]:
        # event lines look like "f<apply_frame>: INIT_ATTRACT"; the check
        # that queued it ran one frame earlier.
        return [int(e.split(":")[0][1:]) - 1 for e in model.events
                if "INIT_ATTRACT" in e]

    if expected_fire is None:
        model, snaps, _armed = run_model(seed, n, arm_frames, hits,
                                         hold_bail, start_seen, toggle_frame,
                                         ptr_frames, 0)
    else:
        model = snaps = None
        for phase in (0, 1, 2):
            m_, s_, _a = run_model(seed, n, arm_frames, hits, hold_bail,
                                   start_seen, toggle_frame, ptr_frames,
                                   phase)
            if fire_frames(m_)[:1] == [expected_fire]:
                model, snaps = m_, s_
                break
        if model is None:
            legality.append(f"attract re-init not reproduced: model fires at "
                            f"{fire_frames(m_)}, golden at f{expected_fire}")
            model, snaps = m_, s_

    # ---- comparison ----------------------------------------------------------
    mismatches = []
    cmp_frames = 0
    for f in range(n):
        if f in excluded:
            continue
        cmp_frames += 1
        snap = snaps[f]
        gold_os = osr[f]
        for i in range(OS_LEN):
            if snap["os"][i] != gold_os[i]:
                mismatches.append((f, f"os ${0x04C0 + i:04X}",
                                    snap["os"][i], gold_os[i]))
        for idx, off in enumerate(BLK_HARD_OFFS):
            if snap["blk_hard"][idx] != blk[f][off]:
                mismatches.append((f, f"blk ${0x3000 + off:04X}",
                                    snap["blk_hard"][idx], blk[f][off]))
        for tag, (off, ln), gold_region in (
                ("msg", SCR_MSG, scr[f]),
                ("rank", SCR_RANK, scr[f]),
                ("title", SCR_TITLE, scr[f])):
            pred = snap[tag]
            for i in range(ln):
                if pred[i] != gold_region[off + i]:
                    mismatches.append((f, f"{tag} ${0x2500 + off + i:04X}",
                                        pred[i], gold_region[off + i]))
        for i in range(ZP_PTRS[1]):
            if snap["ptrs"][i] != zp[f][ZP_PTRS[0] + i]:
                mismatches.append((f, f"zp ${0x00CA + i:04X}",
                                    snap["ptrs"][i], zp[f][ZP_PTRS[0] + i]))

    # ---- legality checks (independent of the model comparison) --------------
    # (a) hits and row changes only on full-VBI, non-excluded frames
    for f in sorted(hits):
        if f not in excluded and (f in hold_bail or f in start_seen):
            legality.append(f"f{f}: hit events on a truncated-VBI frame")
    for row_off, row_len, tag in ((SCR_RANK[0], 8, "rank"),
                                  (SCR_TITLE[0], 8, "title"),
                                  (SCR_MSG[0], 26, "msg")):
        for f in range(1, n):
            if f in excluded:
                continue
            if scr[f][row_off:row_off + row_len] != \
                    scr[f - 1][row_off:row_off + row_len]:
                if f in hold_bail or f in start_seen:
                    legality.append(f"f{f}: {tag} row changed on a "
                                    f"truncated-VBI frame")
    # legality/report: real round-end decisions only (an INIT clears $30A6
    # too — those frames are inside episodes and are filtered out here)
    decisions = [f for f in range(1, n)
                 if blk[f][0xA6] != blk[f - 1][0xA6] and f not in excluded]
    for f in range(1, n):
        prev = osr[f - 1][12] | (osr[f - 1][13] << 8)
        cur = osr[f][12] | (osr[f][13] << 8)
        if cur == ((prev - 1) & 0xFFFF if prev else 0):
            continue
        if f in excluded or f in decisions:
            continue
        legality.append(f"f{f}: unexplained timeout change "
                        f"${prev:04X}->${cur:04X}")
    # (c) invariants
    for f in range(n):
        if blk[f][0xB0] or blk[f][0xB1]:
            legality.append(f"f{f}: $30B0/$30B1 nonzero post-sample")
        if osr[f][15] != 0:
            legality.append(f"f{f}: $04CF nonzero")
        if osr[f][11] != 0x0F:
            legality.append(f"f{f}: $04CB != $0F")
    # (d) report-only zero ranges
    for (a, b) in BLK_ZERO_RANGES:
        for f in range(n):
            for off in range(a, b):
                if blk[f][off]:
                    legality.append(f"f{f}: report-only ${0x3000 + off:04X}"
                                    f" = ${blk[f][off]:02X} (expected 0)")
                    break
    # (e) INIT restores the player-X bytes at every episode resync
    for (_k, _s, e, fc) in episodes:
        if _k == "start" and fc is not None and fc < n:
            if blk[fc][0x8D] != 0x60 or blk[fc][0x8E] != 0xA0:
                legality.append(f"f{fc}: $308D/$308E not at INIT values at "
                                f"the episode resync")

    return {
        "scenario": name,
        "frames": n,
        "cmp_frames": cmp_frames,
        "excluded": sorted(excluded),
        "episodes": episodes,
        "hits": sum(len(v) for v in hits.values()),
        "decisions": decisions,
        "mismatches": mismatches,
        "legality": legality,
        "ptr_frames": sorted(ptr_frames),
        "events": model.events,
    }


def _consol_of(segs, frame: int) -> str:
    for (s, e, consol, _a) in segs:
        if s <= frame <= e:
            return consol
    return "none"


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

    ok = tables_from_image(os.path.join(DATA, "..", "..", "assets",
                                        "atari", "extracted",
                                        "mem_0400_3BFF.bin"))
    print("table self-check ($11D5/$1204/$11F1 vs image):",
          "OK" if ok else ("FAILED" if ok is False else
                           "skipped (image not found)"))
    print()

    hdr = (f"{'scenario':28s} {'frames':>6s} {'cmp':>6s} {'excl':>5s} "
           f"{'mism':>5s} {'hits':>4s} {'dec':>3s} {'leg':>3s}  verdict")
    print(hdr)
    print("-" * (len(hdr) + 10))

    total_mism = 0
    total_leg = 0
    total_bytes = 0
    for name in names:
        r = validate_scenario(name)
        nm = len(r["mismatches"])
        nv = len(r["legality"])
        total_mism += nm
        total_leg += nv
        total_bytes += r["cmp_frames"] * HARD_BYTES_PER_FRAME
        verdict = "PASS" if nm == 0 and nv == 0 else "FAIL"
        print(f"{name:28s} {r['frames']:6d} {r['cmp_frames']:6d} "
              f"{len(r['excluded']):5d} {nm:5d} {r['hits']:4d} "
              f"{len(r['decisions']):3d} {nv:3d}  {verdict}")
        if nm:
            for (f, where, mv, gv) in r["mismatches"][:12]:
                print(f"    mismatch f{f} {where}: model={mv:02X} "
                      f"trace={gv:02X}")
            if nm > 12:
                print(f"    ... {nm - 12} more")
        if nv:
            for v in r["legality"][:8]:
                print(f"    legality: {v}")
        eps = "; ".join(f"{k} f{s}..f{e - 1}" + (f" (count@f{fc})" if fc else "")
                        for (k, s, e, fc) in r["episodes"])
        if eps:
            print(f"    episodes: {eps}")
        if r["ptr_frames"]:
            print(f"    $CA-$CD set at: {r['ptr_frames']}")
        if r["decisions"]:
            print(f"    round-end decisions at: {r['decisions']}")
        if args.verbose:
            for e in r["events"]:
                print(f"      event {e}")

    print("-" * (len(hdr) + 10))
    agree = (100.0 * (total_bytes - total_mism) / total_bytes
             if total_bytes else 0.0)
    print(f"TOTAL: {total_bytes} hard-window bytes compared, "
          f"{total_mism} mismatches, {total_leg} violations "
          f"-> agreement {agree:.4f}%")
    print("threshold: exit 0 iff mismatches == 0 and violations == 0 "
          "(scope exclusions in docs/atari_models.md)")
    return 0 if (total_mism == 0 and total_leg == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())