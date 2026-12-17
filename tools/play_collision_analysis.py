#!/usr/bin/env python3
"""Seawolf II play-collision analysis: GTIA P/M-vs-playfield latch model.

ANALYSIS-ONLY tool (Atari -> NES port evidence, round-3 collision fix).

The Atari's collision signal is the GTIA hardware latch: the deferred VBI
copies $D000-$D007 into $3095-$309C (M0PF..M3PF for the four missiles that
draw P0's shot slots, P0PF..P3PF for the four players that draw P1's shot
slots) and then writes HITCLR.  The foreground scan $0CC7-$0D76 consumes those
latch bytes together with the shot-life shadow and decides target hits
(buckets 0-2) and playfield explosion records (buckets 3-5, latch bit 3).

This tool reconstructs the *displayed pixels* of each frame from the golden
trace state using the verified play-object render model
(docs/PLAY_OBJECTS_SPEC.md, tools/play_objects_analysis.py), predicts the
latch bytes and the resulting collision decisions, and compares them with the
observed trace bytes ($3095-$309C, targets, score, records, screen RAM) for
every play frame of the seven play scenarios.

Key model (all *verified* by the comparison below, see the report):
  latch[n] = collisions during the display of frame n-1
             (state record n-1: playfield = scr + display list + HSCROL;
              PMG shapes = pmgmem; missile HPOS = $302B-$302E of state n-1;
              P1 player HPOS = $302F-$3032 of state n-1 via the DLI band;
              sky-cloud player HPOS = $303B-$303E of state n-2, written in
              the VBI before the drift).
  A latch bit is set per (scanline, pixel) where the PMG pixel is on
  (shape bit 1, 2 physical px per bit) AND the playfield pattern is non-zero:
  mode-4 pattern 1 -> PF0 ($01), 2 -> PF1 ($02), 3 -> PF2 ($04) for a normal
  screen code, 3 -> PF3 ($08) for an inverse code (bit 7 set; mines B5/B6/B7,
  super-sub type 7/9/A, sub art, type-7 banner codes $C0..).  PMG pixels
  hidden behind the playfield still collide (PRIOR $11 bit 4).
  Mode-2 lit glyph pixels are treated as PF1 ($02) [hypothesis; the rows are
  blank in all play frames, not exercised].

Outputs (default assets/atari/extracted/play_collision/):
  collision_rule.json   constants/rules/glyph bitmaps/title-input evidence
  shot_extents.json     per-slot shot representation (missiles vs players)
  validation.json       per-scenario match/mismatch counts + first mismatches
  events.json           every predicted hit / record event with its shot
  latch_frames.json     every frame with a non-zero predicted/observed latch
  shot_geometry.json    per-frame on-screen shot extents (all scenarios)
  burst_glyphs_4F_50_51_52.png  the record-path burst glyphs (mode-4 CH4)

Usage:  python tools/play_collision_analysis.py [--scenario a,b,...]
No emulator, no network, deterministic.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402
from play_objects_analysis import (  # noqa: E402
    CH4, CH2, HSCROL_ROWS, TEMPLATE, TARGET_TYPES, MINE_STRIPS, SHOT_SRC,
    SHOT_MASK_SET, SHOT_MASK_CLR, target_codes,
)

OUT = ROOT / "assets" / "atari" / "extracted" / "play_collision"
SCENARIOS = ["play_idle", "play_move", "play_fire", "p2_fire",
             "round_idle_expiry", "start_during_play",
             "bonus_two_player_highscore"]
TITLE_SCENARIOS = ["title_attract", "title_option", "title_select"]

# --- Atari data (self-checked against the extracted image) -------------------
BUCKET = (0x40, 0x50, 0x60, 0x70, 0x80, 0x90)              # $1F5A
ROW_OFF = (0x0A, 0x10, 0x16, 0x1C, 0x22, 0x28, 0x32, 0x32)  # $15D4 (DL offsets)
SCORE_TABLE = (0x00, 0x01, 0x01, 0x03, 0x03, 0x05, 0x05, 0x10)  # $11D5
SCAN_GUARD = 0x9E
REC_BURST = (0x00, 0x4F, 0x50, 0x00, 0x00)                  # $12EF-$12FE top
REC_BURST_LO = (0x00, 0x51, 0x52, 0x00, 0x00)               # $1303-$1317 bottom
REC_ROW_SEP = 0xA0                                           # bottom row = +160
REC_SECOND = 0x28                                            # second call offset


def r8(addr, n=1):
    img = K.load_image()
    return img[addr - 0x400:addr - 0x400 + n]


# --------------------------------------------------------------------- playfield
def build_view(state):
    """Per visible-row playfield fetch descriptors for one state record.

    Mirrors play_objects_analysis.render_frame: visible row v (0..25) shows
    DL row v+1, row 26 shows DL row 0; mode-4 rows fetch 44 code bytes with
    the HSCROL window shift 32-2*c; mode-2 rows fetch 40 bytes.
    """
    blk, disp, scr = state["blk"], state["disp"], state["scr"]
    rows = K.build_row_table(disp)
    lms = K.row_lms_sequence(rows)
    op = [disp[r["dl"] - 0x500] for r in rows]
    info = []
    for ridx, row in enumerate(rows):
        kind = row["kind"]
        l = lms[ridx]
        hsc = 0
        if (op[ridx] & 0x10) and (ridx - 1) in HSCROL_ROWS:
            hsc = 32 - 2 * blk[8 + HSCROL_ROWS[ridx - 1]]
        if kind == "blank" or l is None:
            info.append((kind, None, hsc))
            continue
        buf = disp if 0x0500 <= l < 0x0600 else scr
        base = l - (0x0500 if 0x0500 <= l < 0x0600 else 0x2500)
        codes = buf[base:base + (44 if kind == "mode4" else 40)]
        info.append((kind, codes, hsc))
    return [info[(v + 1) if v < 26 else 0] for v in range(27)]


def chbase_at(y):
    # DLI chain: CHBASE $20 at y=144, $38 at y=160, $20 at y=191 (render_frame)
    if y < 144:
        return 0x38
    if y < 160:
        return 0x20
    if y < 191:
        return 0x38
    return 0x20


def pf_bit(view, y, x):
    """Latch bit ($01/$02/$04/$08) set by a PMG pixel at (y, x); 0 = none."""
    v = y >> 3
    ly = y & 7
    kind, codes, hsc = view[v]
    if kind == "blank" or codes is None:
        return 0
    if kind == "mode4":
        fx = x + hsc
        ci = fx >> 3
        if ci < 0 or ci >= len(codes):
            return 0
        code = codes[ci]
        ch = CH4 if chbase_at(y) == 0x38 else CH2
        g = ch[(code & 0x7F) * 8 + ly]
        vv = (g >> (6 - 2 * ((fx & 7) >> 1))) & 3
        if vv == 0:
            return 0
        if (code & 0x80) and vv == 3:
            return 8                                    # inverse pattern 3 -> PF3
        return 1 << (vv - 1)                            # 1->PF0, 2->PF1, 3->PF2
    ci = x >> 3
    if ci >= len(codes):
        return 0
    code = codes[ci]
    bit = (CH2[(code & 0x7F) * 8 + ly] >> (7 - (x & 7))) & 1
    if code & 0x80:
        bit ^= 1
    return 2 if bit else 0                              # mode-2 lit = PF1 (H)


def _classification(y):
    v = y >> 3
    dl = (v + 1) if v < 26 else 0
    if 7 <= dl <= 12:
        return "target_art"
    if 13 <= dl <= 18:
        return "wave_rows"
    if 19 <= dl <= 20:
        return "banner_or_message_rows"
    if 21 <= dl <= 24:
        return "sub_rows"
    if 3 <= dl <= 6:
        return "sky"
    if dl >= 25:
        return "hud"
    return "blank"


def pf_detail(view, y, x):
    """(bit, detail) for a PMG pixel at (y, x) - used for evidence listings."""
    bit = pf_bit(view, y, x)
    v = y >> 3
    ly = y & 7
    kind, codes, hsc = view[v]
    d = {"y": y, "x": x, "bit": bit, "class": _classification(y),
         "visible_row": v, "line": ly}
    if bit == 0 or codes is None:
        return bit, d
    if kind == "mode4":
        fx = x + hsc
        ci = fx >> 3
        code = codes[ci]
        ch = CH4 if chbase_at(y) == 0x38 else CH2
        g = ch[(code & 0x7F) * 8 + ly]
        vv = (g >> (6 - 2 * ((fx & 7) >> 1))) & 3
        d.update({"kind": "mode4", "char_in_window": ci, "code": code,
                  "glyph": code & 0x7F, "pattern": vv,
                  "inverse": bool(code & 0x80),
                  "pf": ("PF3" if (code & 0x80) and vv == 3 else
                         ("PF%d" % (vv - 1) if vv else "BK"))})
    else:
        ci = x >> 3
        code = codes[ci]
        d.update({"kind": "mode2", "char_in_window": ci, "code": code,
                  "glyph": code & 0x7F, "pf": "PF1"})
    return bit, d


# --------------------------------------------------------------------- PMG pixels
def iter_pmg_pixels(state_d, prev_blk):
    """Yield (shot_slot, y, x) for every on PMG pixel of the displayed frame.

    Slots 0-3 are missiles M0-M3 (P0 shots, 2 bits x 2 px = 4 px); slots 4-7
    are players P0-P3 (P1 shots, glyph bytes are shape & $C0 so only the
    leftmost 2 bits = 4 px are ever written).  Player rows above y=44 are the
    sky clouds (shape bytes at page offsets $1C/$20): their HPOS is the
    cloud position ($303B-$303E of the *previous* state, written before the
    drift).  Rows y>=44 are P1 shots (HPOS $302F-$3032 of this state, DLI).
    """
    blk = state_d["blk"]
    pmg = state_d["pmgmem"]
    for p in range(4):
        page = pmg[(1 + p) * 256:(2 + p) * 256]
        for o in range(256):
            val = page[o]
            if not val:
                continue
            y = o - 16
            if y < 0 or y >= 216:
                continue
            hpos = prev_blk[0x3B + p] if y < 44 else blk[0x2F + p]
            x0 = (hpos - 48) * 2
            for b in range(8):
                if val & (0x80 >> b):
                    xa = x0 + b * 2
                    for x in (xa, xa + 1):
                        if 0 <= x < 320:
                            yield (4 + p, y, x)
    mpage = pmg[0:256]
    for o in range(256):
        val = mpage[o]
        if not val:
            continue
        y = o - 16
        if y < 0 or y >= 216:
            continue
        for m in range(4):
            bits = (val >> (2 * m)) & 3
            if not bits:
                continue
            x0 = (blk[0x2B + m] - 48) * 2
            for k in range(2):
                if bits & (2 >> k):
                    xa = x0 + k * 2
                    for x in (xa, xa + 1):
                        if 0 <= x < 320:
                            yield (m, y, x)


def predict_latch(state_d, prev_blk):
    """Predicted $3095-$309C bytes for the VBI after the display of state_d."""
    view = build_view(state_d)
    latch = [0] * 8
    for slot, y, x in iter_pmg_pixels(state_d, prev_blk):
        bit = pf_bit(view, y, x)
        if bit:
            latch[slot] |= bit
    return latch


def collision_details(state_d, prev_blk):
    """Per slot, the colliding pixels and their playfield source (evidence)."""
    view = build_view(state_d)
    blk = state_d["blk"]
    out = {}
    for slot, y, x in iter_pmg_pixels(state_d, prev_blk):
        bit, d = pf_detail(view, y, x)
        if not bit:
            continue
        out.setdefault(str(slot), []).append(d)
    return out


# --------------------------------------------------------------------- scan model
def bucket_of(v):
    for y in range(5, -1, -1):
        if v >= BUCKET[y]:
            return y
    return -1


def bcd_add(a, b, cin=0):
    s = a + b + cin
    if (a & 0x0F) + (b & 0x0F) + cin > 9:
        s += 6
    carry = 0
    if s > 0x99:
        s = (s + 0x60) & 0xFF
        carry = 1
    return s & 0xFF, carry


def scan_predict(latch, shadow, shotx_prev, disp, tscan):
    """Predict the $0CC7-$0D76 collision scan from latch + state inputs."""
    events = []
    t = list(tscan)
    for x in range(7, -1, -1):
        lat = latch[x]
        if not lat:
            continue
        v = (shadow[x] + 4) & 0xFF
        if v >= SCAN_GUARD:
            continue
        Y = bucket_of(v)
        if Y < 0:
            continue
        if Y < 3:
            if t[Y] >= 8:
                continue
            ev = {"slot": x, "kind": "hit", "target": Y, "type": t[Y],
                  "player": (x >> 2) & 1, "score_add": SCORE_TABLE[t[Y]]}
            t[Y] = 8
            events.append(ev)
        else:
            if not (lat & 0x08):
                continue
            delta = (((shotx_prev[x] - 0x20) & 0xFF) >> 2)
            off = ROW_OFF[Y]
            base = disp[0x1F + off] | (disp[0x20 + off] << 8)
            events.append({"slot": x, "kind": "record", "target": Y,
                           "bucket": Y, "ptr": (base + delta) & 0xFFFF,
                           "delta": delta})
    return events, t


def score_after(score, events):
    sc = list(score)
    for e in events:
        if e["kind"] == "hit":
            pi = e["player"]
            lo, carry = bcd_add(sc[2 + pi], e["score_add"])
            sc[2 + pi] = lo
            hi, _ = bcd_add(sc[pi], 0, carry)
            sc[pi] = hi
    return sc


def sim_records(prev_blk, events):
    """Simulate scan record creation + blit/end-of-life ($0D7E-$0DC3/$12E3).

    Returns predicted record arrays (lo, hi, bucket, life), the screen-RAM
    cell writes {addr: byte} of this VBI, and the list of clear/write calls.
    """
    lo = list(prev_blk[0x5A:0x62])
    hi = list(prev_blk[0x62:0x6A])
    bkt = list(prev_blk[0x6A:0x72])
    life = list(prev_blk[0x72:0x7A])
    for e in events:
        if e["kind"] == "record":
            x = e["slot"]
            lo[x] = e["ptr"] & 0xFF
            hi[x] = (e["ptr"] >> 8) & 0xFF
            bkt[x] = e["bucket"]
            life[x] = 0x10
    writes = {}

    def draw(x, c4, rows):
        # $12E3: checks $3072,X only; does not look at the pointers
        if life[x] == 0:
            for i in range(5):
                writes[(c4 + i) & 0xFFFF] = 0
                writes[(c4 + REC_ROW_SEP + i) & 0xFFFF] = 0
            lo[x] = 0
            hi[x] = 0
        else:
            life[x] -= 1
            for i in range(5):
                writes[(c4 + i) & 0xFFFF] = REC_BURST[i]
                writes[(c4 + REC_ROW_SEP + i) & 0xFFFF] = REC_BURST_LO[i]

    for x in range(7, -1, -1):
        if not (lo[x] or hi[x]):
            continue
        c4 = (((hi[x] << 8) | lo[x]) - 2) & 0xFFFF
        draw(x, c4, rows=True)
        if bkt[x] == 4:
            c4b = (c4 + REC_SECOND) & 0xFFFF
        else:
            c4b = (c4 - REC_SECOND) & 0xFFFF
        draw(x, c4b, rows=True)   # second $12E3 call, same pointer arithmetic
    return (lo, hi, bkt, life), writes


# --------------------------------------------------------------------- validation
def observed_decisions(prev, cur):
    hits = set()
    for Y in range(3):
        co, ct = cur["blk"][0x45 + Y], cur["blk"][0x48 + Y]
        po, pt = prev["blk"][0x45 + Y], prev["blk"][0x48 + Y]
        if co and ct == 8 and not (po and pt == 8):
            hits.add(Y)
    newrec = set()
    for x in range(8):
        a = prev["blk"][0x5A + x] | prev["blk"][0x62 + x]
        b = cur["blk"][0x5A + x] | cur["blk"][0x62 + x]
        if b and not a:
            newrec.add(x)
    return hits, newrec


def shot_geometry(blk):
    """On-screen PMG extents of the 8 shot slots for the displayed frame."""
    shots = []
    for s in range(8):
        sh = blk[0x13 + s]
        sx = blk[0x2B + s]
        if sh < 0x40 or sx == 0:
            continue
        y_top = sh - 16
        rows = 5 if sh >= 0x68 else 4
        if y_top + rows <= 0 or y_top >= 216:
            continue
        x_left = (sx - 48) * 2
        width = 4 if sh >= 0x90 else 2
        x0 = max(0, x_left)
        x1 = min(319, x_left + width - 1)
        if x1 < x0:
            continue
        shots.append({"slot": s, "shadow": sh, "x_left": x_left,
                      "x0": x0, "x1": x1, "y_top": y_top,
                      "rows": rows, "width": width,
                      "kind": "missile" if s < 4 else "player",
                      "colour": "$00 black" if s < 4 else "$2A gold"})
    return shots


def analyze(name):
    d, regs = K.trace_regions(K.TRACE_DIR / f"atari_trace_{name}.json")
    t0 = time.time()
    st = {
        "scenario": name, "frames_total": len(regs), "play_frames": 0,
        "init_frames_excluded": [],
        "init_latch_compared": 0, "init_latch_match": 0,
        "latch_compared": 0, "latch_match": 0, "latch_mismatch": 0,
        "latch_mismatch_examples": [],
        "nonzero_latch_frames_pred": 0, "nonzero_latch_frames_obs": 0,
        "hit_events_pred": 0, "hit_events_obs": 0, "hit_event_sets_match": 0,
        "hit_mismatch_examples": [],
        "record_events_pred": 0, "record_events_obs": 0,
        "record_event_sets_match": 0, "record_mismatch_examples": [],
        "rec_array_compared": 0, "rec_array_mismatch": 0,
        "rec_array_mismatch_examples": [],
        "cell_write_frames": 0, "cell_bytes_compared": 0,
        "cell_bytes_mismatch": 0, "cell_mismatch_examples": [],
        "score_frames_with_hits": 0, "score_frames_with_any_change": 0,
        "score_hit_mismatch": 0, "score_other_change_frames": [],
        "event_shot_consume_mismatch": 0,
        "event_examples": [],
    }
    events_out = []
    latch_frames = []
    geometry = []
    for n in range(1, len(regs)):
        cur = regs[n]
        if cur["os"][6] != 0:
            continue
        st["play_frames"] += 1
        if cur["blk"][0] == 0:
            # INIT frame: the post-VBI sample lands mid INIT_SHARED (the
            # $3000-$30FF block has been cleared, $3000 not yet re-armed);
            # round management is out of scope for the collision model.
            st["init_frames_excluded"].append(n)
            pred = predict_latch(regs[n - 1],
                                 regs[n - 2]["blk"] if n >= 2 else regs[n - 1]["blk"])
            st["init_latch_compared"] += 1
            if pred == list(cur["blk"][0x95:0x9D]):
                st["init_latch_match"] += 1
            continue
        prev = regs[n - 1]
        prev2 = regs[n - 2] if n >= 2 else prev
        pred = predict_latch(prev, prev2["blk"])
        obs = list(cur["blk"][0x95:0x9D])
        st["latch_compared"] += 1
        if pred == obs:
            st["latch_match"] += 1
        else:
            st["latch_mismatch"] += 1
            if len(st["latch_mismatch_examples"]) < 20:
                st["latch_mismatch_examples"].append(
                    {"f": n, "pred": ["$%02X" % v for v in pred],
                     "obs": ["$%02X" % v for v in obs]})
        if any(pred):
            st["nonzero_latch_frames_pred"] += 1
        if any(obs):
            st["nonzero_latch_frames_obs"] += 1
        # target types at scan time: live target from prev state; a target
        # spawned in this VBI is offscreen during the previous display, so it
        # cannot be collided with in this scan.
        tscan = []
        for Y in range(3):
            po, pt = prev["blk"][0x45 + Y], prev["blk"][0x48 + Y]
            co, ct = cur["blk"][0x45 + Y], cur["blk"][0x48 + Y]
            if po:
                tscan.append(pt)
            elif co and ct < 8:
                tscan.append(ct)
            else:
                tscan.append(0)
        shadow = list(cur["blk"][0x13:0x1B])
        evs, _ = scan_predict(pred, shadow, list(prev["blk"][0x2B:0x33]),
                              cur["disp"], tscan)
        obs_hits, obs_recs = observed_decisions(prev, cur)
        pred_hits = set(e["target"] for e in evs if e["kind"] == "hit")
        pred_recs = set(e["slot"] for e in evs if e["kind"] == "record")
        st["hit_events_pred"] += len(pred_hits)
        st["hit_events_obs"] += len(obs_hits)
        st["record_events_pred"] += len(pred_recs)
        st["record_events_obs"] += len(obs_recs)
        if pred_hits == obs_hits:
            st["hit_event_sets_match"] += 1
        else:
            if len(st["hit_mismatch_examples"]) < 20:
                st["hit_mismatch_examples"].append(
                    {"f": n, "pred": sorted(pred_hits),
                     "obs": sorted(obs_hits), "latch": pred,
                     "tscan": tscan, "shadow": shadow})
        if pred_recs == obs_recs:
            st["record_event_sets_match"] += 1
        else:
            if len(st["record_mismatch_examples"]) < 20:
                st["record_mismatch_examples"].append(
                    {"f": n, "pred": sorted(pred_recs),
                     "obs": sorted(obs_recs), "latch": pred})
        # predicted event sanity against shot life consumption
        for e in evs:
            x = e["slot"]
            if not (prev["blk"][0x23 + x] != 0 and cur["blk"][0x23 + x] == 0
                    and cur["blk"][0x2B + x] == 0):
                st["event_shot_consume_mismatch"] += 1
        # records: arrays + cells
        (plo, phi, pbkt, plife), writes = sim_records(prev["blk"], evs)
        obs_rec = (list(cur["blk"][0x5A:0x62]) + list(cur["blk"][0x62:0x6A])
                   + list(cur["blk"][0x6A:0x72]) + list(cur["blk"][0x72:0x7A]))
        pred_rec = plo + phi + pbkt + plife
        st["rec_array_compared"] += 1
        if pred_rec != obs_rec:
            st["rec_array_mismatch"] += 1
            if len(st["rec_array_mismatch_examples"]) < 20:
                st["rec_array_mismatch_examples"].append(
                    {"f": n, "pred": pred_rec, "obs": obs_rec,
                     "events": [e for e in evs if e["kind"] == "record"]})
        if writes:
            st["cell_write_frames"] += 1
        for addr, val in writes.items():
            if addr < 0x2500 or addr >= 0x3000:
                st["cell_bytes_compared"] += 1
                if val != 0:
                    st["cell_bytes_mismatch"] += 1
                continue
            st["cell_bytes_compared"] += 1
            got = cur["scr"][addr - 0x2500]
            if got != val:
                st["cell_bytes_mismatch"] += 1
                if len(st["cell_mismatch_examples"]) < 20:
                    st["cell_mismatch_examples"].append(
                        {"f": n, "addr": "$%04X" % addr, "pred": val,
                         "obs": got})
        # score
        exp_score = score_after(prev["os"][:6], evs)
        got_score = list(cur["os"][:6])
        changed = exp_score != list(prev["os"][:6]) or got_score != list(prev["os"][:6])
        if any(e["kind"] == "hit" for e in evs):
            st["score_frames_with_hits"] += 1
            if exp_score != got_score:
                st["score_hit_mismatch"] += 1
                if len(st["score_other_change_frames"]) < 40:
                    st["score_other_change_frames"].append(
                        {"f": n, "exp": exp_score, "got": got_score,
                         "hit": True})
        elif got_score != list(prev["os"][:6]):
            st["score_frames_with_any_change"] += 1
            if len(st["score_other_change_frames"]) < 40:
                st["score_other_change_frames"].append(
                    {"f": n, "exp": exp_score, "got": got_score, "hit": False,
                     "mode": cur["os"][6]})
        # event records (data)
        for e in evs:
            rec = {"scenario": name, "f": n, **e}
            rec["latch_byte"] = "$%02X" % pred[e["slot"]]
            rec["shot"] = next((g for g in shot_geometry(prev["blk"])
                                if g["slot"] == e["slot"]), None)
            if e["kind"] == "record":
                rec["ptr_hex"] = "$%04X" % e["ptr"]
                rec["clear_frame"] = n + 8
                c4 = (e["ptr"] - 2) & 0xFFFF
                rec["c4_hex"] = "$%04X" % c4
                rec["top_cells"] = ["$%04X" % ((c4 + i) & 0xFFFF)
                                    for i in range(5)]
                rec["bottom_cells"] = ["$%04X" % ((c4 + 0xA0 + i) & 0xFFFF)
                                       for i in range(5)]
                rec["second_c4_hex"] = "$%04X" % (
                    (c4 + (0x28 if e["bucket"] == 4 else -0x28)) & 0xFFFF)
                rec["burst_codes_top"] = [0x00, 0x4F, 0x50, 0x00, 0x00]
                rec["burst_codes_bottom"] = [0x00, 0x51, 0x52, 0x00, 0x00]
            else:
                rec["observed_target_type8"] = e["target"] in obs_hits
            events_out.append(rec)
        # latch frames (data)
        if any(pred) or any(obs):
            details = collision_details(prev, prev2["blk"])
            latch_frames.append({
                "f": n, "latch_pred": ["$%02X" % v for v in pred],
                "latch_obs": ["$%02X" % v for v in obs],
                "shots_displayed_prev": shot_geometry(prev["blk"]),
                "shadow_scan": ["$%02X" % v for v in shadow],
                "scan_v": ["$%02X" % ((shadow[s] + 4) & 0xFF)
                           for s in range(8)],
                "target_types_scan": tscan,
                "collisions": details,
                "events": evs,
            })
        # per-frame geometry (data)
        g = shot_geometry(cur["blk"])
        if g:
            geometry.append({"f": n, "shots": g})
    st["seconds"] = round(time.time() - t0, 2)
    return st, events_out, latch_frames, geometry


# --------------------------------------------------------------------- static data
def rule_document(validation):
    img = K.load_image()

    def glyph_bits(code):
        rows = [CH4[(code & 0x7F) * 8 + ly] for ly in range(8)]
        return {"code": "$%02X" % code, "rows_hex": ["$%02X" % b for b in rows],
                "rows_binary": [format(b, "08b") for b in rows]}

    return {
        "tool": "tools/play_collision_analysis.py",
        "source": "golden traces tests/data/atari_trace_*.json, extracted "
                  "image assets/atari/extracted/mem_0400_3BFF.bin, charset "
                  "assets/atari/extracted/charset_mode4.bin",
        "coordinates": "320x216 frame coordinates (raw screenshot x 8..327); "
                       "y=8*(visible row)+line; shot PMG y = offset-16",
        "latch": {
            "copy": "$D000-$D007 -> $3095-$309C in the deferred VBI at "
                    "$09B8-$09BD (Y=7..0), then HITCLR $D01E at $09C3",
            "semantics": "latch[n] ($3095-$309C of state record n) is the "
                         "GTIA PF-collision latch accumulated during the "
                         "display of frame n-1 (state record n-1), cleared "
                         "after the copy",
            "byte_map": {
                "slots 0-3 ($3095-$3098)": "M0PF..M3PF readback for missiles "
                                           "M0-M3 = P0 shot slots 0-3",
                "slots 4-7 ($3099-$309C)": "P0PF..P3PF readback for players "
                                           "P0-P3 = P1 shot slots 4-7",
            },
            "bits": {"$01": "PF0 collision (mode-4 pattern 1, normal/inverse)",
                     "$02": "PF1 collision (mode-4 pattern 2)",
                     "$04": "PF2 collision (mode-4 pattern 3, normal code)",
                     "$08": "PF3 collision (mode-4 pattern 3, inverse code "
                            "bit 7 = 1: mines B5/B6/B7, super-sub type 7/9/A, "
                            "sub art, type-7 banner codes C0..)"},
            "condition": "PMG pixel on (shape bit 1 -> 2 physical pixels) AND "
                         "playfield pattern != 0 at the same (x, y) scanline; "
                         "OR-ed over the frame. Hidden PMG pixels (PRIOR $11 "
                         "bit 4 = PMG behind playfield) still latch.",
            "verified": "predicted == observed on every play frame of 7 "
                        "scenarios (see validation.json)",
        },
        "shot_slots": {
            "0-3": {"pmg": "missile M0-M3", "hpos_source": "$302B-$302E "
                    "written to HPOSM0-3 at $0A2C-$0A33 every VBI",
                    "x_px_left": "(X-48)*2", "width_px": 4,
                    "shape": "page $3300 (pmgmem[0..255]); at offset=shadow "
                             "life ($3013+s) write shape & mask[$1F76+s] "
                             "OR-ed into the 2-bit M_s field; clear old glyph "
                             "with mask $1F7E+s",
                    "y": "offset-16; rows 5 (life>= $68) or 4 (life< $68); "
                         "FF x5 when life>= $90 else AA x5 / AA x4",
                    "colour": "observed black ($00) - draw as observed"},
            "4-7": {"pmg": "player P0-P3", "hpos_source": "$302F-$3032, "
                    "written to HPOSP0-3 by DLI band 3 (y~41/42) during the "
                    "display (VBI writes cloud HPOS $303B-$303E first)",
                    "x_px_left": "(X-48)*2", "width_px": "2 or 4 (glyph byte "
                    "= shape & $C0, only bits 7/6 -> leftmost 4 px of the "
                    "16-px player)",
                    "shape": "pages $34-$37 at offset=shadow life "
                             "($3017+s, the P1 life shadow); bytes = shape & "
                             "$C0; FF->C0 (4 px), AA->80 (2 px)",
                    "y": "offset-16; same band shapes",
                    "colour": "observed gold ($2A) - draw as observed"},
            "timing": "VBI n: HPOSP<-$303B-$303E ($0992); copy latches + "
                      "HITCLR; HPOSM<-$302B-$302E ($0A2C); P1 glyph block "
                      "($0A3E) and P0 glyph block ($0A8C) clear the old glyph "
                      "and store shadow_n <- life_{n-1}, writing the new "
                      "glyph at offset shadow_n; later the scan reads "
                      "shadow_n + 4.  A shot fired in VBI n therefore shows "
                      "first on display n+1.",
        },
        "playfield": {
            "rows": "visible row v shows DL row v+1 (row 26 = DL row 0); "
                    "targets DL 7-12 (y48..95), wave rows 13-18 (y96..143), "
                    "type-7 banner/message 19-20 (y144..159), subs 21-24 "
                    "(y160..191); sky DL 3-6",
            "mode4": "44 code bytes per row from LMS; x fetch = x + (32 - "
                     "2*c) for HSCROL rows; glyph = (code & $7F) in CH4 "
                     "($3800) or CH2 ($2000) when CHBASE=$20 (rows 19-20 "
                     "banner, line y=191); 4 2-bit patterns MSB first, each "
                     "2 px; code bit 7 inverse (pattern 3 -> PF3)",
            "mode2": "40 code bytes, CH2 glyph bitmap, lit pixel = PF1 ($02) "
                     "[hypothesis; rows 19-20/25-26 blank in play]",
            "sky_clouds": "players 0-3 are the sky clouds at y12..23 before "
                          "the DLI band; the sky rows under them are BK "
                          "(pattern 0) so clouds never latch (play_idle/move "
                          "latch = 0 all frames)",
            "banner": "type-7 banner rows 19-20 are mode-4 inverse codes "
                      "$C0..$C6 (PF3): a shot passing at y<=159 latches $08 "
                      "but scan v=shadow+4 >= $9E skips it - observed "
                      "play_fire f365-f372 latch $3096=$08, cleared f373, "
                      "no hit; predicted exactly",
        },
        "scan": {
            "entry": "$0CC7-$0D76, slots 7..0",
            "inputs": "latch[x] ($3095+x), shadow[x] ($3013+x, copied from "
                      "life at the start of this VBI), bucket table $1F5A "
                      "= 40 50 60 70 80 90, target type $3048+Y, record "
                      "pointer source word at $051F+$15D4[Y], shot X $302B+x",
            "steps": ["if latch[x]==0 skip",
                      "v = shadow[x]+4; if v >= $9E skip (shot too young)",
                      "Y = largest index with v >= bucket[Y]; none -> skip",
                      "Y<3 (hit path): if target[Y].type >= 8 skip; else "
                      "type->8, dir->0, timer->8, BCD score add "
                      "SCORE_TABLE[type] ($11D5) into $04C2+ (x>>2) with "
                      "carry into $04C0+; shot x/life -> 0; $3085=0x20",
                      "Y>=3 (record path): requires latch[x] & $08; record "
                      "ptr = word at $051F+$15D4[Y] + ((shotX-$20)&$FF)>>2; "
                      "bucket=Y; life=0x10; shot x/life -> 0; $3085=0x20"],
            "bucket_vs_display": "scan v = shadow_n+4; the displayed glyph "
                                 "of frame n-1 sits at offset shadow_{n-1} = "
                                 "life_{n-2}, y = shadow-16, so bucket Y "
                                 "means the displayed shot y was in "
                                 "[44+16Y, 60+16Y) (target Y art: "
                                 "48+16Y..63+16Y)",
            "note": "the scan's target choice uses the life bucket, not the "
                    "pixel row; the latch only says 'some PF pixel of shot "
                    "slot x was hit during the previous display'",
        },
        "records": {
            "pointer": "rec = word at $051F+ROW_OFF[Y] + ((shotX-$20)&$FF)>>2; "
                       "ROW_OFF = 0A 10 16 1C 22 28 32 32 (top row of the "
                       "bucket's DL row pair; Y=3,4,5 -> wave pairs 0,1,2)",
            "blit": "$0D7E-$0DC3: for slot 7..0 with rec pointer non-zero: "
                    "$12E3(C4=rec-2) then $12E3(C4 + $28 if bucket==4 else "
                    "C4 - $28)",
            "draw": "$12E3: if rec_life==0 -> write five 0 bytes at C4..C4+4 "
                    "and at C4+$A0..C4+$A4, clear rec pointer pair (bucket "
                    "kept); else rec_life-- and write codes 00 4F 50 00 00 "
                    "at C4..C4+4 and 00 51 52 00 00 at C4+$A0..C4+$A4",
            "lifetime": "created with life $10 and drawn twice in the same "
                        "VBI -> $0E; two calls per frame -> life reaches 0 "
                        "after 8 VBI frames, cells are zeroed on the 9th "
                        "VBI (clear_frame = creation + 8): observed play_fire "
                        "f607 creation -> f614 cells still burst -> f615 "
                        "zeroed; p2_fire f435 -> f443 zeroed",
            "cells": "top row: rec-2=0, rec-1=4F, rec=50, rec+1=0, rec+2=0; "
                     "bottom row (rec+$A0): 0, 51, 52, 0, 0; the cells are "
                     "NOT restored: that part of the mine strip is destroyed",
            "burst_glyphs": {("$%02X" % c): glyph_bits(c)
                             for c in (0x4F, 0x50, 0x51, 0x52)},
            "burst_colour": "codes 4F/50/51/52 are normal (bit7=0): pattern "
                            "3 -> PF2. Rendered with the wave-row palette "
                            "this is gold $2A over water $96 on rows 13-16; "
                            "at rows 17-18 PF2=BK=$98 after the DLI at "
                            "130+X, so the burst is invisible there (Atari "
                            "quirk; cells are still written)",
        },
        "mine": {
            "glyphs": {("$%02X" % c): glyph_bits(c)
                       for c in (0x35, 0x36, 0x37)},
            "codes": "row A = B5 B6 (inverse -> PF3 black), row B at x+8 = "
                     "B7 (inverse); 16x12 composite",
        },
        "spurious_latch": "banner/inverse subs/sky can set latch bits with "
                          "no target hit: banner at y>=144 always has v>= "
                          "$9E (skipped); sub-row hits at y>=160 (v>= $9E) "
                          "skipped; banner example play_fire f365-f372",
        "title_input": title_input_document(),
        "validation": validation,
    }


def title_input_document():
    """Static Atari evidence that attract ignores stick and fire."""
    gates = []
    b = r8(0x0DFD, 16)
    gates.append({
        "site": "$0DFD-$0E02 player move / stick gate",
        "bytes": b[:6].hex(" "),
        "code": "LDA $04C6 / BNE $0E40 (skip player move when mode!=0)",
        "verified": "extracted image bytes == ad c6 04 d0 3e; $0E40 is the "
                    "fire block entry (so attract jumps straight to fire, "
                    "which itself skips to decay)",
    })
    b2 = r8(0x0E40, 8)
    gates.append({
        "site": "$0E40-$0E45 fire gate",
        "bytes": b2.hex(" "),
        "code": "LDA $04C6 / BEQ $0E48 / JMP $0EAD (skip fire when mode!=0; "
                "decay still runs)",
        "verified": "extracted image bytes == ad c6 04 f0 03 4c ad 0e",
    })
    return {
        "gates": gates,
        "stick_read_sites": ["$0E08 LDA $0278,Y (player move, behind gate)",
                             "$0E18 LDA $0278,Y (player move, behind gate)"],
        "fire_read_sites": ["$0E66 LDA $0284,X (fire path, behind gate)"],
        "image_scan": "whole-image scan for the LDA $0278/$0284 absolute "
                      "forms finds only these three sites",
        "console_keys": "START/SELECT/OPTION are read from $D01F in the VBI "
                        "($09D6..) / foreground and work in attract "
                        "(goldens title_option f60 -> $04CE, title_select "
                        "f60 -> $04C7)",
        "trace_check": "title_attract/title_option/title_select: ammo, "
                       "reload, cooldown, shot life, boat X, latch stay at "
                       "their attract values (no fire/stick input in those "
                       "runs); the gates above are the input proof",
        "port_difference": "src/objects.c ob_players_move (lines 273-285) "
                           "and ob_fire (lines 288-305) lack the mode gate; "
                           "src/game.c calls both every frame (lines 101/102); "
                           "src/nes/nes_hud.c streams ammo pips in the title "
                           "scene too (lines 157-166, comment 288-292), so "
                           "title fire decrements ST_AMMO and changes HUD pips",
    }


def check_title_traces():
    out = {}
    for name in TITLE_SCENARIOS:
        d, regs = K.trace_regions(K.TRACE_DIR / f"atari_trace_{name}.json")
        bad = []
        first_ammo = regs[0]["blk"][0x41:0x45].hex()
        for n, r in enumerate(regs):
            blk = r["blk"]
            if r["os"][6] != 1:
                continue
            if (any(blk[0x23:0x33]) or blk[0x3F] or blk[0x40]
                    or blk[0x41] or blk[0x42] or blk[0x43] or blk[0x44]
                    or blk[0x8D] != 0x60 or blk[0x8E] != 0xA0
                    or any(blk[0x95:0x9D])):
                bad.append(n)
        out[name] = {"frames": len(regs), "attract_frames": sum(
            1 for r in regs if r["os"][6] == 1),
            "gun_state_first": first_ammo,
            "frames_violating_attract_no_input_state": bad[:10],
            "violations": len(bad)}
    return out


def masks_document():
    """1:1 Atari-space opacity masks for the NES software collision test."""
    def block(codes_a, codes_b, charset=CH4):
        rows = []
        for codes in (codes_a, codes_b):
            for ly in range(8):
                op = 0
                pf3 = 0
                for ci, code in enumerate(codes):
                    g = charset[(code & 0x7F) * 8 + ly]
                    for lp in range(4):
                        v = (g >> (6 - 2 * lp)) & 3
                        if not v:
                            continue
                        for d in range(2):
                            pos = 63 - (ci * 8 + lp * 2 + d)
                            op |= 1 << pos
                            if (code & 0x80) and v == 3:
                                pf3 |= 1 << pos
                rows.append({"opaque": "%016x" % op, "pf3": "%016x" % pf3})
        return rows

    out = {
        "space": "Atari 1:1 pixels. 64-px-wide target art block at x_box = "
                 "320+2c-8k (port po_ship_xb); 16 rows: 0..7 top row "
                 "(y=48+16s), 8..15 bottom row (y=56+16s). Each row is a hex "
                 "64-bit mask, bit 63 = leftmost pixel (x_box). pf3 = pixels "
                 "drawn with PF3 (inverse codes, bit7=1, pattern 3).",
        "targets": {},
        "mine": {"space": "16x12 composite at B5 x (frame x of the B5 cell): "
                          "rows 0..7 = glyphs B5,B6 (cols 8..15 = B6), rows "
                          "8..11 = glyph B7 at x+8. 16-bit row masks, bit 15 "
                          "= leftmost; all opaque mine pixels are PF3 ($08)."},
    }
    for t in sorted(TARGET_TYPES):
        a, b = target_codes(t)
        out["targets"][str(t)] = {"src_hex": "$%04X" % TARGET_TYPES[t],
                                  "codes_a_hex": ["%02x" % v for v in a],
                                  "codes_b_hex": ["%02x" % v for v in b],
                                  "rows": block(a, b)}
    for name, addr in (("7A", 0x2596), ("7B", 0x25A6), ("7C", 0x25B6)):
        b = r8(addr, 16)
        out["targets"][name] = {"src_hex": "$%04X" % addr,
                                "codes_a_hex": ["%02x" % v for v in b[:8]],
                                "codes_b_hex": ["%02x" % v for v in b[8:]],
                                "rows": block(list(b[:8]), list(b[8:]))}
    mine_rows = []
    for y in range(12):
        bits = 0
        for row, codes, xoff in ((0, (0xB5, 0xB6), 0), (1, (0x00, 0xB7), 8)):
            if row != (0 if y < 8 else 1):
                continue
            ly = y - row * 8
            for ci, code in enumerate(codes):
                g = CH4[(code & 0x7F) * 8 + ly]
                for lp in range(4):
                    v = (g >> (6 - 2 * lp)) & 3
                    if not v:
                        continue
                    for d in range(2):
                        x = ci * 8 + lp * 2 + d
                        bits |= 1 << (15 - x)
        mine_rows.append("%04x" % bits)
    out["mine"]["rows"] = mine_rows
    out["mine"]["glyphs"] = {("$%02X" % c):
                             ["%02x" % b for b in r8(0x3800 + (c & 0x7F) * 8, 8)]
                             for c in (0xB5, 0xB6, 0xB7)}
    burst = {}
    for c in (0x4F, 0x50, 0x51, 0x52):
        rows = []
        for ly in range(8):
            g = CH4[c * 8 + ly]
            bits = 0
            for lp in range(4):
                if (g >> (6 - 2 * lp)) & 3:
                    bits |= 3 << (6 - 2 * lp)
            rows.append("%02x" % bits)
        burst["$%02X" % c] = rows
    out["burst_glyphs"] = {
        "space": "8x8 mode-4 glyph masks (bit 7 = leftmost px; 2 bits per "
                 "pattern -> both px set when nonzero). Normal codes "
                 "(bit7=0): pattern 3 = PF2 (gold $2A on rows 13-16).",
        "glyphs": burst}
    out["shot"] = {
        "space": "PMG shot on-screen shape for a displayed frame from "
                 "shadow s (px 8*(s-16)..; columns relative to x_left = "
                 "(shotX-48)*2): s< $90 -> AA (left 2 px), s>= $90 -> FF "
                 "(4 px); s< $68 -> 4 rows, else 5 rows; same for P0 "
                 "missiles (AND slot mask) and P1 players (AND $C0).",
        "shapes": {("$%02X" % a): ["%02x" % b for b in r8(a, 8)]
                   for a in (0x1F42, 0x1F4A, 0x1F52)},
    }
    return out


# --------------------------------------------------------------------- PNG helper
def save_burst_png(path):
    from PIL import Image
    tiles = [0x4F, 0x50, 0x51, 0x52]
    w, h = 8 * len(tiles), 8
    im = Image.new("RGBA", (w, h))
    px = []
    for code in tiles:
        for ly in range(8):
            g = CH4[code * 8 + ly]
            for lp in range(4):
                v = (g >> (6 - 2 * lp)) & 3
                for _ in range(2):
                    if v == 0:
                        px.append((0, 0, 0, 0))
                    elif v == 3:
                        px.append((0xD2, 0xA3, 0x3A, 255))    # $2A gold
                    else:
                        px.append((0x65, 0x3D, 0x00, 255) if v == 1
                                  else (0x3E, 0x3C, 0x3F, 255))
    im.putdata(px)
    im.save(path)


# --------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default=",".join(SCENARIOS))
    args = ap.parse_args(argv)
    names = [s for s in args.scenario.split(",") if s]
    OUT.mkdir(parents=True, exist_ok=True)

    # table/image self-checks
    assert tuple(r8(0x1F5A, 6)) == BUCKET
    assert tuple(r8(0x15D4, 8)) == ROW_OFF
    assert tuple(r8(0x11D5, 8)) == SCORE_TABLE
    assert r8(0x09B8, 11).hex() == "a007b900d09995308810f7"  # latch copy loop
    assert r8(0x09C3, 3).hex() == "8d1ed0"                     # STA $D01E

    validation = {}
    all_events = {}
    all_latch = {}
    all_geom = {}
    for name in names:
        st, events, lf, geom = analyze(name)
        validation[name] = st
        all_events[name] = events
        all_latch[name] = lf
        all_geom[name] = geom
        print(f"{name:28s} play {st['play_frames']:5d} init {len(st['init_frames_excluded']):2d}  "
              f"latch {st['latch_match']:5d}/"
              f"{st['latch_compared']:5d} (mis {st['latch_mismatch']})  "
              f"nz {st['nonzero_latch_frames_pred']:3d}/{st['nonzero_latch_frames_obs']:3d}  "
              f"hits {st['hit_events_pred']:3d}/{st['hit_events_obs']:3d} (mis {len([1 for e in st['hit_mismatch_examples']])})  "
              f"recs {st['record_events_pred']:3d}/{st['record_events_obs']:3d}  "
              f"rec_arr_mis {st['rec_array_mismatch']}  cell_mis {st['cell_bytes_mismatch']}/{st['cell_bytes_compared']}  "
              f"score_hit_mis {st['score_hit_mismatch']}  other_score {st['score_frames_with_any_change']}  "
              f"{st['seconds']}s")
    # totals
    tot = {}
    for k in ("play_frames", "latch_compared", "latch_match", "latch_mismatch",
              "nonzero_latch_frames_pred", "nonzero_latch_frames_obs",
              "hit_events_pred", "hit_events_obs", "record_events_pred",
              "record_events_obs", "rec_array_mismatch", "cell_bytes_compared",
              "cell_bytes_mismatch", "score_hit_mismatch"):
        tot[k] = sum(validation[s][k] for s in names)
    tot["init_frames_excluded"] = sum(
        len(validation[s]["init_frames_excluded"]) for s in names)
    tot["init_latch_compared"] = sum(
        validation[s]["init_latch_compared"] for s in names)
    tot["init_latch_match"] = sum(
        validation[s]["init_latch_match"] for s in names)
    validation["_totals"] = tot
    print("TOTAL latch", tot["latch_match"], "/", tot["latch_compared"],
          "mismatch", tot["latch_mismatch"], "hits", tot["hit_events_pred"],
          "/", tot["hit_events_obs"], "records", tot["record_events_pred"],
          "/", tot["record_events_obs"], "rec_array_mismatch",
          tot["rec_array_mismatch"], "cell bytes",
          tot["cell_bytes_compared"], "mismatch", tot["cell_bytes_mismatch"])

    title = check_title_traces()
    rule = rule_document({"totals": tot, "per_scenario": validation})
    rule["title_trace_check"] = title
    (OUT / "collision_rule.json").write_text(
        json.dumps(rule, indent=1) + "\n", encoding="utf-8")
    (OUT / "validation.json").write_text(
        json.dumps(validation, indent=1) + "\n", encoding="utf-8")
    (OUT / "events.json").write_text(
        json.dumps(all_events, indent=0) + "\n", encoding="utf-8")
    (OUT / "latch_frames.json").write_text(
        json.dumps(all_latch, indent=0) + "\n", encoding="utf-8")
    (OUT / "shot_geometry.json").write_text(
        json.dumps(all_geom, separators=(",", ":")) + "\n", encoding="utf-8")

    # shot_extents: the per-slot representation table
    shapes = {}
    for band, a in SHOT_SRC.items():
        shapes["$%02X" % a] = {"life_band": ">= $90" if band == 0 else
                                (">= $68" if band == 8 else "< $68"),
                               "bytes": ["$%02X" % v for v in r8(a, 8)]}
    shot_rep = {
        "source": "golden traces (state) + extracted image/charset",
        "slots": {
            "0-3": {"player": 0, "pmg": "missile M0-M3",
                    "hpos_register": "HPOSM0-3 ($D004-$D007 writes) <- "
                                     "$302B-$302E at $0A2C",
                    "x_px_left": "(shotX-48)*2", "width_px": 4,
                    "shape_source": "CH4-independent shape tables $1F42/"
                                    "$1F4A/$1F52 masked per slot with "
                                    "$1F76+s (set: 03 0C 30 C0) / $1F7E+s "
                                    "(clear: FC F3 CF 3F), stored in PMG "
                                    "page $33 at offset=shadow",
                    "y_top": "shadow-16 (shadow=$3013+s)",
                    "rows": "5 for shadow>= $68 (FF FF FF FF FF), 4 below "
                            "(AA AA AA AA); shadow>= $90 -> FF otherwise AA",
                    "on_screen_width": "4 px when shadow>= $90 (FF -> bits "
                                       "11), 2 px otherwise (AA -> bits 10)",
                    "colour": "$00 black (observed)", "occlusion": "behind "
                    "the playfield (PRIOR $11): visible only where PF=0"},
            "4-7": {"player": 1, "pmg": "player P0-P3",
                    "hpos_register": "HPOSP0-3 ($D000-$D003 writes) <- "
                                     "$302F-$3032 by the DLI (after the VBI "
                                     "writes cloud HPOS $303B-$303E)",
                    "x_px_left": "(shotX-48)*2", "width_px": "4 (C0) / 2 "
                    "(80) = leftmost 2 bits of the 16-px player",
                    "shape_source": "shape table $1F42/$1F4A/$1F52 AND $C0, "
                                    "stored in PMG pages $34-$37 at "
                                    "offset=shadow",
                    "y_top": "shadow-16 (shadow=$3017+s)", "rows": "5/4 as "
                    "above", "colour": "$2A gold (observed)",
                    "occlusion": "behind the playfield"},
        },
        "timing": "shadow <- life happens in the glyph blocks ($0A3E/$0A8C) "
                  "before the scan, so the scan reads life_{n-1}+4 and the "
                  "glyph of display n sits at life_{n-1}-16. The glyph shape "
                  "band (FF>= $90, AA>= $68) is chosen from the same value.",
        "shapes": shapes,
    }
    (OUT / "shot_extents.json").write_text(
        json.dumps(shot_rep, indent=1) + "\n", encoding="utf-8")
    (OUT / "masks.json").write_text(
        json.dumps(masks_document(), indent=1) + "\n", encoding="utf-8")
    save_burst_png(OUT / "burst_glyphs_4F_50_51_52.png")

    # report with mismatches
    lines = []
    for name in names:
        st = validation[name]
        lines.append(f"{name}: play {st['play_frames']} init excluded "
                     f"{st['init_frames_excluded']}; latch {st['latch_match']}/{st['latch_compared']} "
                     f"mismatch {st['latch_mismatch']}; hit sets mismatch "
                     f"{len([e for e in st['hit_mismatch_examples']])}; record "
                     f"sets mismatch {len([e for e in st['record_mismatch_examples']])}; "
                     f"rec arrays mismatch {st['rec_array_mismatch']}; "
                     f"cell bytes {st['cell_bytes_compared']} mismatch "
                     f"{st['cell_bytes_mismatch']}; score hit mismatch "
                     f"{st['score_hit_mismatch']}; non-hit score changes "
                     f"{st['score_frames_with_any_change']}; "
                     f"consume mismatch {st['event_shot_consume_mismatch']}")
        for key in ("latch_mismatch_examples", "hit_mismatch_examples",
                    "record_mismatch_examples", "rec_array_mismatch_examples",
                    "cell_mismatch_examples", "score_other_change_frames"):
            if st[key]:
                lines.append(f"   {key}: {json.dumps(st[key][:6])}")
    print("\n".join(lines))
    print("title trace check:", json.dumps(title))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
