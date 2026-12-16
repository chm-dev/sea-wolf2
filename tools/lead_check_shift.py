#!/usr/bin/env python3
"""Lead experiment: does the play capture's vertical content sit one screen
line lower than the DLI event table says?  Tests small vertical shifts and
per-row colour fits for the band colours."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402
from analyse_display import CMAP  # noqa: E402


def main() -> int:
    out = Path(sys.argv[1])
    ram = (out / "ram_play.bin").read_bytes()
    shot = Image.open(out / "screen_play.png").convert("RGB")
    EV = json.loads((ROOT / "tests" / "data" / "atari_raster_events.json").read_text())

    def colours_at(sl):
        c = {"BK": 0x36, "PF0": 0x0E, "PF1": 0x0E, "PF2": 0x0C}
        for e in EV["events"]:
            if sl >= e["line"]:
                for w in e["writes"]:
                    reg = w["reg"]
                    val = w["value"]
                    v = val[0] if isinstance(val, list) else val
                    if reg in ("COLBK", "COLBK+COLPF2"):
                        c["BK"] = v
                        if reg == "COLBK+COLPF2":
                            c["PF2"] = v
                    elif reg in ("COLPF0", "COLPF1", "COLPF2"):
                        c[reg] = v
        return c

    # screen colour of a decoded pixel as a "register" index
    rows = K.build_row_table(ram[0x500:0x600])
    seq = K.row_lms_sequence(rows)
    counters = list(ram[0x3008:0x3011])
    cs2 = ram[0x2000:0x2400]
    cs4 = K.CHARSET_MODE4

    def decode(shift: int) -> Image.Image:
        img = Image.new("RGB", (320, 216))
        px = img.load()
        for r in range(27):
            kind, lms = rows[r]["kind"], seq[r]
            for ly in range(8):
                c = colours_at(r * 8 + ly + shift)
                for x in range(320):
                    if kind == "blank" or lms is None:
                        px[x, r * 8 + ly] = CMAP.get(c["BK"], (255, 0, 255))
                        continue
                    if kind == "mode4":
                        hpx = 2 * counters[K.HSCROL_ROWS[r]] if r in K.HSCROL_ROWS else 0
                        bpos = x + hpx
                        code = ram[lms + (bpos // 8) % 40]
                        g = code & 0x7F
                        byte = cs4[g * 8 + ly]
                        ci = (byte >> (6 - 2 * ((bpos % 8) // 2))) & 3
                        if code & 0x80:
                            ci = 3 - ci
                        reg = ("BK", "PF0", "PF1", "PF2")[ci]
                    else:
                        code = ram[lms + ((x >> 3) % 40)]
                        on = (cs2[(code & 0x7F) * 8 + ly] >> (7 - (x & 7))) & 1
                        if code & 0x80:
                            on ^= 1
                        reg = "PF1" if on else "BK"
                    px[x, r * 8 + ly] = CMAP.get(c[reg], (255, 0, 255))
        return img

    for shift in range(-2, 4):
        # compare only the colour-independent *shape*: map each pixel to a
        # colour-class rank per row (dominant colours sorted) is complex;
        # instead compare band boundary lines directly:
        img = decode(shift)
        # count exact matches
        ref = shot.crop((8, 0, 328, 216))
        same = sum(1 for y in range(216) for x in range(320)
                   if img.getpixel((x, y)) == ref.getpixel((x, y)))
        # band boundary lines in the decoded image (bg colour changes at x=2)
        dec_b = []
        prev = None
        for y in range(216):
            v = img.getpixel((2, y))
            if v != prev:
                dec_b.append((y, v))
                prev = v
        ref_b = []
        prev = None
        for y in range(216):
            v = ref.getpixel((2, y))
            if v != prev:
                ref_b.append((y, v))
                prev = v
        print(f"shift {shift:+d}: match {100*same/69120:6.2f}%  dec bands "
              f"{[(y, '%02X%02X%02X' % v) for y, v in dec_b[:8]]}")
        print(f"                 ref bands "
              f"{[(y, '%02X%02X%02X' % v) for y, v in ref_b[:8]]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
