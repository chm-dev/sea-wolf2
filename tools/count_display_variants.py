#!/usr/bin/env python3
"""Stage 1 step 5 (G0/G1 add-on): measure the fine-X / coarse tile-variant
workload of G0 option A (pre-shifted tiles, no raster kernel) over the golden
traces.

For every moving row (the 8 HSCROL row-pairs: targets 0-2 = rows 7-12, waves
0-2 = rows 13-18, players 0-1 = rows 21-24) and every static graphics/text row
(3-6, 19-20, 25-26) this enumerates, over ALL frames of the 11 goldens:

  * the observed (coarse, fine) combinations: coarse = LMS & 3 (byte offset of
    the row's LMS pointer inside its 4-byte step), fine = the HSCROL counter
    value (0-3) the DLI writes for that row pair;
  * the distinct 8x8 source cells each variant touches (mode-4: one screen-RAM
    byte column = 4 logical = 8 physical px wide, 8 lines tall; mode-2: one
    byte column of the bit plane, same cell convention);
  * the distinct 0.8x-resampled 8x8 NES tiles it produces, using the accepted
    mapping x_atari = floor((x_nes+0.5)*5/4) (docs/FEASIBILITY.md section 3):
    output tile column t samples source columns 10t..10t+9;
  * totals against the NES budget: 256 tiles per BG pattern table, 512 tiles
    in an 8 KiB CHR-RAM.

State enumeration: (mode $04C6, level $04CE, player $04C7) per frame from the
`os` region. Observed vs unobserved (mode,level,player) combinations are
reported; no golden plays the ENSIGN level, so that region is listed as
unobserved rather than guessed.

LMS pointers / counters are cross-checked byte-for-byte against
docs/display_model_state.json (same walk as tools/atari_dlkit.build_row_table
over the trace's own disp/blk regions). Every count printed here is measured
over the goldens - nothing is estimated.

Deterministic: fixed iteration order, no randomness, no timestamps.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atari_dlkit as K  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TRACE_DIR = ROOT / "tests" / "data"
OUT_JSON = ROOT / "assets" / "atari" / "extracted" / "display_variants.json"

PAIRS = {  # object -> (row_a, row_b)
    "targets0": (7, 8), "targets1": (9, 10), "targets2": (11, 12),
    "waves0": (13, 14), "waves1": (15, 16), "waves2": (17, 18),
    "player0": (21, 22), "player1": (23, 24),
}
ROW2PAIR = {r: name for name, (a, b) in PAIRS.items() for r in (a, b)}
STATIC_ROWS = [3, 4, 5, 6, 19, 20, 25, 26]


def tile_compact(key: tuple) -> bytes:
    """8x8 tile key -> 64 bytes of (color/pixel*2 + inverse)."""
    return bytes(v[0] * 2 + v[1] for line in key for v in line)


def row_strip(blob: bytes, base: int, lms: int, kind: str) -> list:
    off = lms - base
    if kind == "mode4":
        # HSCROL bit-4 rows prefetch 4 extra glyph bytes (32 px): fetch 44.
        return [list(blob[off + ly * 40: off + ly * 40 + 44]) for ly in range(8)]
    return [list(blob[off + ly * 40: off + ly * 40 + 40]) for ly in range(8)]


def render_row(strip: list, counter: int, kind: str) -> tuple[bytes, bytes]:
    """Return (32 compact tile bytes strip, 40-byte-column cell digest)."""
    tiles = bytearray()
    cells = bytearray()
    for col in range(40):
        cells += bytes(strip[ly][col] for ly in range(8))
    for t in range(32):
        for ly in range(8):
            for lx in range(8):
                x_src = K.src_x_for_nes(8 * t + lx)
                if kind == "mode4":
                    # DL bit 4 rows: window = 8*LMS + 32 - 2*counter (px).
                    ci, inv = K.mode4_pixel(strip[ly], x_src, 32 - counter * 2, ly)
                else:
                    ci, inv = K.mode2_pixel(strip[ly], x_src, counter)
                tiles.append(ci * 2 + inv)
    return bytes(tiles), bytes(cells)


def main() -> int:
    dms = json.loads((ROOT / "docs" / "display_model_state.json").read_text())
    row_table = dms["scenarios"][0]["row_table"]
    assert all(s["row_table"] == row_table for s in dms["scenarios"])

    per_pair = {n: {"combos": {}, "tiles": set(), "cells": set(),
                    "states": set(), "combo_tiles": {}} for n in PAIRS}
    mismatch_log = []
    static_tiles = set()
    global_tiles = set()
    states_seen = set()
    xcheck_fail = 0
    xcheck_n = 0
    renders = 0
    row_skips = 0
    IMG = K.load_image()

    for scen in dms["scenarios"]:
        name = scen["scenario"]
        td = json.loads((TRACE_DIR / f"atari_trace_{name}.json").read_text())
        regions = td["meta"]["format"]["regions"]
        cur = {r: bytearray(td["frames"][0]["full"][r]) for r in regions}
        frames = td["frames"]
        dframes = {d["f"]: d for d in scen["frames"]}
        last_key = {}   # row -> (kind, lms, counter, scr-slice) of last render

        for fi in range(1, len(frames)):
            for r, diff in frames[fi].items():
                if r == "i":
                    continue
                for off, v in diff.items():
                    cur[r][int(off)] = v
            scr, disp, blk, osr = cur["scr"], cur["disp"], cur["blk"], cur["os"]
            m, p, l = osr[0x06], osr[0x07], osr[0x0E]
            states_seen.add((m, l, p))
            rows = K.build_row_table(disp)
            lms_seq = K.row_lms_sequence(rows)
            dfr = dframes.get(fi)
            if dfr is not None:
                xs, cs = dfr.get("x"), dfr.get("c")
                j = 0
                for r in range(27):
                    hi = row_table[r]["hscrol_idx"]
                    if hi is None:
                        continue
                    if lms_seq[r] != xs[j]:
                        xcheck_fail += 1
                        if len(mismatch_log) < 60:
                            mismatch_log.append((name, fi, r, "lms",
                                                 hex(lms_seq[r] or 0), hex(xs[j])))
                    if cs is not None and blk[8 + hi] != cs[j]:
                        xcheck_fail += 1
                        if len(mismatch_log) < 60:
                            mismatch_log.append((name, fi, r, "counter",
                                                 blk[8 + hi], cs[j]))
                    j += 1
                xcheck_n += 1
            for r in range(27):
                hi = row_table[r]["hscrol_idx"]
                kind = rows[r]["kind"]
                lms = lms_seq[r]
                if lms is None or kind == "blank":
                    continue
                moving = hi is not None
                counter = blk[8 + hi] if moving else 0
                if moving:
                    pr = per_pair[ROW2PAIR[r]]
                    pr["combos"][(lms & 3, counter)] = \
                        pr["combos"].get((lms & 3, counter), 0) + 1
                    pr["states"].add((m, l, p))
                if 0x2500 <= lms and lms + 320 <= 0x3000:
                    blob, base = scr, 0x2500
                elif 0x0500 <= lms and lms + 320 <= 0x0600:
                    blob, base = disp, 0x0500
                elif 0x0400 <= lms and lms + 320 <= 0x3C00:
                    blob, base = IMG, 0x0400
                else:
                    row_skips += 1
                    continue
                curbytes = bytes(blob[lms - base: lms - base + 320])
                prev = last_key.get(r)
                if prev is not None and prev[0] == kind and prev[1] == lms \
                        and prev[2] == counter and prev[3] == curbytes:
                    continue
                last_key[r] = (kind, lms, counter, curbytes)
                strip = row_strip(blob, base, lms, kind)
                tiles, cells = render_row(strip, counter, kind)
                renders += 1
                chunk = [tiles[i * 64:(i + 1) * 64] for i in range(32)]
                if moving:
                    pr = per_pair[ROW2PAIR[r]]
                    ct = pr["combo_tiles"].setdefault((lms & 3, counter), set())
                    ct.update(chunk)
                    pr["tiles"].update(chunk)
                    pr["cells"].update(
                        (c, cells[c * 8:(c + 1) * 8]) for c in range(40))
                    global_tiles.update(chunk)
                else:
                    static_tiles.update(chunk)
                    global_tiles.update(chunk)

    print("== moving-row variant counts (measured over the 11 goldens) ==")
    for name in PAIRS:
        pr = per_pair[name]
        combos = sorted(pr["combos"].items())
        print(f"{name:9s} rows {PAIRS[name]}  (coarse,fine):frames = "
              + ", ".join(f"({c},{f}):{n}" for (c, f), n in combos))
        print(f"          distinct resampled tiles: {len(pr['tiles'])}   "
              f"distinct source cells: {len(pr['cells'])}   "
              f"states(m,l,p): {sorted(pr['states'])}")
        ct = {k: len(v) for k, v in pr["combo_tiles"].items()}
        print(f"          tiles per (coarse,fine) variant: "
              + ", ".join(f"({c},{f}):{n}" for (c, f), n in sorted(ct.items())))
    tot_moving = set()
    for name in PAIRS:
        tot_moving |= per_pair[name]["tiles"]
    allu = tot_moving | static_tiles
    print(f"TOTAL distinct moving-row tiles: {len(tot_moving)}")
    print(f"distinct static-row tiles:       {len(static_tiles)}")
    print(f"ALL observed distinct tiles:     {len(allu)}")
    print(f"  vs budget: 256 tiles per BG pattern table, 512 per 8 KiB CHR-RAM")
    print(f"tile renders performed (cache-skipped): {renders}")
    print(f"row fetches skipped (LMS window not covered by any blob): {row_skips}")
    print(f"states seen (mode,level,player): {sorted(states_seen)}")
    all_states = {(m, l, p) for m in (0, 1) for l in (0, 1) for p in (0, 1)}
    print(f"unobserved (mode,level,player):  {sorted(all_states - states_seen)}")
    print(f"LMS/counter cross-check vs display_model_state: {xcheck_n} frames, "
          f"{xcheck_fail} mismatches")
    for mb in mismatch_log[:20]:
        print("   mismatch:", mb)

    out = {
        "note": "measured over tests/data/atari_trace_*.json, cross-checked "
                "against docs/display_model_state.json; coarse=LMS&3, "
                "fine=HSCROL counter 0-3; tiles = 0.8x-resampled 8x8 NES tiles "
                "(x_atari=floor((x_nes+0.5)*5/4), tile column t samples source "
                "columns 10t..10t+9); source cell = one screen-RAM byte column "
                "(mode-4: 4 logical = 8 physical px wide, 8 lines).",
        "pairs": {n: {"rows": list(PAIRS[n]),
                      "combos_coarse_fine_frames":
                          {f"{c},{f}": c2 for (c, f), c2 in
                           sorted(per_pair[n]["combos"].items())},
                      "tiles_per_variant_coarse_fine":
                          {f"{c},{f}": len(v) for (c, f), v in
                           sorted(per_pair[n]["combo_tiles"].items())},
                      "distinct_tiles": len(per_pair[n]["tiles"]),
                      "distinct_source_cells": len(per_pair[n]["cells"]),
                      "states_mlp": [list(s) for s in sorted(per_pair[n]["states"])]}
                  for n in PAIRS},
        "totals": {"moving_tiles": len(tot_moving),
                   "static_tiles": len(static_tiles),
                   "all_observed_tiles": len(allu),
                   "budget_per_pattern_table": 256,
                   "budget_8k_chr_ram": 512},
        "states_seen_mlp": [list(s) for s in sorted(states_seen)],
        "states_unobserved_mlp": [list(s) for s in sorted(all_states - states_seen)],
        "xcheck_frames": xcheck_n,
        "xcheck_mismatches": xcheck_fail,
    }
    OUT_JSON.write_text(json.dumps(out, indent=1) + "\n")
    print("wrote", OUT_JSON)
    return 1 if xcheck_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())