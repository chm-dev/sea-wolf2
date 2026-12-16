#!/usr/bin/env python3
"""Stage 2 asset pipeline, step 1: extracted title frame.

Produces the 320x216 Atari title frame that `tools/gen_nes_art.py` converts to
NES CHR/nametable data:

  assets/atari/extracted/screens/title_frame_atari.png   320x216 RGB, one pixel
                                                         per Atari screen pixel
  assets/atari/extracted/screens/title_frame.json       geometry/provenance

Source: the Stage 0 capture `shots/stage0/atari_title.png` (336x224, the
booted Seawolf II title screen; see docs/FEASIBILITY.md and
tools/make_08_preview.py for the capture geometry).  The capture's rows do not
line up 1:1 with the ANTIC screen lines, so this tool *fits* the vertical
offset: it decodes the four mode-2 text rows (Atari display rows 19, 20, 25,
26) from the static game image (`mem_0400_3BFF.bin` + `charset_mode2.bin` +
the DLI band schedule) and searches the offset that makes those decoded rows
best match the capture, then extracts the whole 320x216 screen with that
offset.

Why a capture and not a screen-RAM decode: measured 2026-12-16 (Stage 2,
build/scratch/st2 probes) - the static image's screen RAM does not contain the
visible title picture.  The display list's LMS values step by 40 bytes between
adjacent picture rows, a rendered mode-4 tile grid of those rows is noise, and
a per-row search over $2500-$2F00 found no region reproducing the capture's
picture; the palette-fit step already classified the picture's pixels
(clouds/hills/boats/sun) as *unmodelled outliers* (palette_fit.json
`outlier_clusters`: #C0C0D0, #F0E0F0, #005000, #D0A030, #603000, #F0E080 on
screen rows 2-6).  Stage 3 (display engine) must resolve the real screen
layout against the validated display model; until then the capture is the only
faithful source for the title picture, and it is committed here so the
pipeline stays reproducible.

Rows that the capture does not cover (the top few lines, which are ANTIC blank
rows anyway) are filled with the DLI band-schedule backdrop colour for that
line, which is exactly what a blank row displays.

Deterministic: fixed iteration order, no randomness, no timestamps in the
output (the JSON records the capture sha256 for provenance only).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
EX = ROOT / "assets" / "atari" / "extracted"
IMAGE = EX / "mem_0400_3BFF.bin"
IMAGE_BASE = 0x0400
OUT = EX / "screens"

# DLI band schedule (docs/FEASIBILITY.md section 2; tools/check_palette_fit.py).
INIT = {"BK": 0x36, "PF0": 0x0E, "PF1": 0x0E, "PF2": 0x0C}
BAND_EVENTS = [
    (24, {"BK": 0x38}),
    (32, {"BK": 0x3A}),
    (40, {"BK": 0x3C}),
    (48, {"PF1": 0x04, "PF0": 0x24, "PF2": 0x2A, "BK": 0x94}),
    (88, {"BK": 0x96}),
    (136, {"BK": 0x98, "PF2": 0x98}),
    (168, {"PF2": 0x2A, "PF1": 0x04}),
    (200, {"PF2": 0x98, "PF1": 0x00}),
]

# mode-2 rows to fit against (display row -> LMS in the static image)
FIT_ROWS = {19: 0x2696, 20: 0x26BE, 25: 0x0580, 26: 0x05A8}


def regs_at(line: int) -> dict:
    cur = dict(INIT)
    for ln, upd in BAND_EVENTS:
        if line >= ln:
            cur.update(upd)
    return cur


def load_palette_map() -> dict[int, tuple[int, int, int]]:
    pf = json.loads((EX / "palette_fit.json").read_text())
    out: dict[int, tuple[int, int, int]] = {}
    for v, d in pf["atari_colour_map"].items():
        if d["rgb"]:
            out[int(v[1:], 16)] = tuple(int(d["rgb"][1 + 2 * i:3 + 2 * i], 16) for i in range(3))
    for v, d in pf["atari_rgb_measured_median_crosscheck"].items():
        out.setdefault(int(v[1:], 16), tuple(d["median"]))
    return out


def decode_text_row(img: bytes, rgb_of: dict, lms: int, line0: int) -> list[list[tuple]]:
    """8 scanlines x 320 px of RGB for one mode-2 row starting at screen line
    `line0` (used for the band registers)."""
    cs2 = (EX / "charset_mode2.bin").read_bytes()
    regs = regs_at(line0)
    rows = []
    for ly in range(8):
        row = []
        for x in range(320):
            addr = lms + ly * 40 + (x >> 3)
            o = addr - IMAGE_BASE
            byte = img[o] if 0 <= o < len(img) else 0
            code = byte & 0x7F
            g = cs2[code * 8 + ly]
            bit = 1 if g & (0x80 >> (x & 7)) else 0
            inv = byte & 0x80
            if inv:
                reg = "PF1" if bit == 0 else "BK"
            else:
                reg = "BK" if bit == 0 else "PF1"
            row.append(rgb_of[regs[reg]])
        rows.append(row)
    return rows


def near(a, b, tol=30) -> bool:
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2]) <= tol


def fit_offset(capture: Image.Image, decoded: dict[int, list[list[tuple]]]) -> tuple[int, dict]:
    """Best vertical offset: capture row = screen line + offset.  Scored over
    the four decoded text rows."""
    px = capture.load()
    best = None
    per_row = {}
    for off in range(-24, 9):
        total = 0
        for row, lines in decoded.items():
            y0 = row * 8 + off
            if y0 < 0 or y0 + 8 > capture.size[1]:
                total -= 100000
                continue
            ok = 0
            for ly in range(8):
                for x in range(320):
                    if near(lines[ly][x], px[x + 8, y0 + ly]):
                        ok += 1
            total += ok
            per_row[row] = ok
        if best is None or total > best[0]:
            best = (total, off, per_row)
    return best[1], per_row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--capture", default=str(ROOT / "shots" / "stage0" / "atari_title.png"))
    ap.add_argument("--out-dir", default=str(OUT))
    ap.add_argument("--force", action="store_true", help="overwrite existing outputs")
    args = ap.parse_args()

    cap_path = Path(args.capture)
    if not cap_path.exists():
        print(f"ERROR: capture not found: {cap_path}\n"
              f"       The Stage 0 capture lives in shots/ (git-ignored); re-create it with\n"
              f"       tools/atari_capture_stage0.py or pass --capture.", file=sys.stderr)
        return 2
    out_dir = Path(args.out_dir)
    png_out = out_dir / "title_frame_atari.png"
    json_out = out_dir / "title_frame.json"
    if (png_out.exists() or json_out.exists()) and not args.force:
        print(f"ERROR: {png_out} / {json_out} already exist; use --force", file=sys.stderr)
        return 2

    cap = Image.open(cap_path).convert("RGB")
    if cap.size != (336, 224):
        print(f"ERROR: capture {cap.size} != (336, 224)", file=sys.stderr)
        return 2

    img = IMAGE.read_bytes()
    rgb_of = load_palette_map()
    decoded = {r: decode_text_row(img, rgb_of, lms, r * 8) for r, lms in FIT_ROWS.items()}
    off, per_row = fit_offset(cap, decoded)

    # backdrop colour per screen line for lines the capture does not cover
    frame = Image.new("RGB", (320, 216))
    fx = frame.load()
    covered = 0
    for y in range(216):
        cy = y + off
        regs = regs_at(y)
        bk = rgb_of[regs["BK"]]
        for x in range(320):
            cx = x + 8
            if 0 <= cy < 224 and 0 <= cx < 336:
                fx[x, y] = cap.getpixel((cx, cy))
                covered += 1
            else:
                fx[x, y] = bk
    frame.save(png_out)

    meta = {
        "tool": "tools/extract_title_frame.py",
        "capture": str(cap_path.relative_to(ROOT)).replace("\\", "/"),
        "capture_sha256": hashlib.sha256(cap_path.read_bytes()).hexdigest(),
        "capture_size": list(cap.size),
        "frame_size": [320, 216],
        "geometry": {
            "screen_x_to_capture_x": 8,
            "screen_y_to_capture_y": off,
            "note": ("capture row = screen line + offset (negative offset: the capture "
                     "starts above ANTIC screen line 0); screen lines the capture does "
                     "not cover are filled with the DLI band-schedule backdrop colour "
                     "(those lines are ANTIC blank rows)"),
        },
        "fit": {
            "rows": {str(r): {"lms": f"${l:04X}", "matched_px": per_row.get(r, 0)}
                     for r, l in FIT_ROWS.items()},
            "matched_px_total": sum(per_row.values()),
            "scored_px_total": 4 * 8 * 320,
        },
        "pixels_from_capture": covered,
        "pixels_from_backdrop": 320 * 216 - covered,
    }
    json_out.write_text(json.dumps(meta, indent=1) + "\n")
    print(f"wrote {png_out.relative_to(ROOT)} ({covered} px from capture, "
          f"{320 * 216 - covered} px backdrop fill)")
    print(f"wrote {json_out.relative_to(ROOT)}: offset={off} "
          f"matched {sum(per_row.values())}/{4 * 8 * 320} text px")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())