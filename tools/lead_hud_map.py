#!/usr/bin/env python3
"""Lead: measure the Atari HUD cell map (rows / columns / glyphs).

Read-only analysis.  Sources:
  * golden traces  tests/data/atari_trace_<scenario>.json  (screen codes)
  * live capture   lead_probe_out/ram_play.bin (full 64K RAM dump)
  * screenshots    shots/recon/atari_*.png, lead_probe_out/screen_play.png
                    (pixel columns of the dark HUD text)

Prints, per source: for visible rows 23..26 the DL kind/LMS, the 40 screen
codes, the decoded mode-4 glyph art (4 logical px per byte), and the pixel
columns that carry ink.  No game file is modified.

usage: python tools/lead_hud_map.py [scenario frame]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402
from analyse_display import reconstruct, row_buffer  # noqa: E402

CS4 = K.CHARSET_MODE4
CS2 = K.img_slice(K.load_image(), 0x2000, 0x400)
CI_CH = ".XoO"          # mode-4 2-bit colour index -> ascii


def codes_at(regions, lms):
    """40 screen codes of one row at LMS (disp window or screen RAM)."""
    buf, off = row_buffer(regions, lms)
    if buf is None:
        return None
    return list(buf[off:off + 40])


def glyph_art(code):
    """8 rows x 4 logical px of one mode-4 glyph (bit7 = inverse)."""
    inv = code & 0x80
    g = code & 0x7F
    out = []
    for ly in range(8):
        gb = CS4[g * 8 + ly]
        row = ""
        for lp in range(4):
            ci = (gb >> (6 - 2 * lp)) & 3
            if inv:
                ci = 3 - ci
            row += CI_CH[ci]
        out.append(row)
    return out


def show_codes(tag, regions, rows=(23, 24, 25, 26)):
    live = K.build_row_table(regions["disp"])
    seq = K.row_lms_sequence(live)
    for r in rows:
        src = (r + 1) % 27
        kind, lms = live[src]["kind"], seq[src]
        codes = codes_at(regions, lms) if lms is not None else None
        print(f"  {tag} visible row {r:2d} <- dl row {src:2d} {kind:5s} "
              f"lms={('$%04X' % lms) if lms else '-'}")
        if codes is None:
            print("      (no buffer)")
            continue
        print("      codes: " + " ".join(f"{c:02X}" for c in codes))
        # glyph art: print the 8 scanlines of the row, 4 chars per code cell
        for ly in range(8):
            line = ""
            for c in codes:
                inv = c & 0x80
                g = c & 0x7F
                gb = CS4[g * 8 + ly]
                for lp in range(4):
                    ci = (gb >> (6 - 2 * lp)) & 3
                    if inv:
                        ci = 3 - ci
                    line += CI_CH[ci]
            print(f"      ly{ly}: {line}")


def ink_columns(png, rows=(23, 24, 25, 26)):
    """Per visible row: 8-px columns carrying non-dominant pixels."""
    im = Image.open(png).convert("RGB")
    crop = im.crop((8, 0, 328, 216))
    px = crop.load()
    for r in rows:
        y0 = r * 8
        cnt = Counter()
        for y in range(y0, y0 + 8):
            for x in range(320):
                cnt[px[x, y]] += 1
        bg = cnt.most_common(1)[0][0]
        cols = []
        for c in range(40):
            ink = 0
            for y in range(y0, y0 + 8):
                for x in range(c * 8, c * 8 + 8):
                    if px[x, y] != bg:
                        ink += 1
            if ink:
                cols.append((c, ink))
        print(f"  {Path(png).name} row {r:2d} bg={bg} "
              f"ink cols: {cols}")
        print(f"      colours: {cnt.most_common(6)}")


def main() -> int:
    scen = sys.argv[1] if len(sys.argv) > 1 else "play_idle"
    frame = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    trace = ROOT / "tests" / "data" / f"atari_trace_{scen}.json"
    if trace.exists():
        d, regions = reconstruct(trace, frame)
        print(f"== golden trace {scen} f{frame}  regions="
              f"{ {k: len(v) for k, v in regions.items()} }")
        show_codes("golden", regions)
    ram = ROOT / "lead_probe_out" / "ram_play.bin"
    if ram.exists():
        b = ram.read_bytes()
        regions = {"disp": b[0x0500:0x0600], "scr": b[0x2500:0x3000],
                   "blk": b[0x3000:0x3100]}
        print("== live capture ram_play.bin")
        show_codes("live", regions)
    for png in ("lead_probe_out/screen_play.png",
                "shots/recon/atari_play_idle.png",
                "shots/recon/atari_play_player1.png",
                "shots/recon/atari_play_reload_lock.png",
                "shots/recon/atari_play_hits_score.png",
                "shots/recon/atari_bonus_rank_message.png",
                "shots/recon/atari_timer_end.png",
                "shots/recon/atari_play_high_score.png"):
        p = ROOT / png
        if p.exists():
            ink_columns(p)
    # charset comparison for the HUD codes of interest
    print("== charset $2000 vs $3800 (first 16 glyphs, mode2 1bpp vs "
          "mode4 2bpp raw bytes)")
    for g in range(16):
        print(f"  g{g:02X} m2={CS2[g*8:g*8+8].hex()} "
              f"m4={CS4[g*8:g*8+8].hex()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())