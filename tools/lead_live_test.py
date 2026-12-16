#!/usr/bin/env python3
"""Lead: register-model decode of a live Atari RAM dump, pixel compare to the
live Altirra screenshot.

usage: python tools/lead_live_test.py <outdir> [title|play]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import atari_dlkit as K  # noqa: E402
from analyse_display import CMAP  # noqa: E402

# live raster event table (dli plan), screen-line based
EV = json.loads((ROOT / "tests" / "data" / "atari_raster_events.json").read_text())


def colours_at(screen_line: int) -> dict:
    c = {"BK": 0x36, "PF0": 0x0E, "PF1": 0x0E, "PF2": 0x0C}
    for e in EV["events"]:
        if screen_line >= e["line"]:
            for w in e["writes"]:
                reg = w["reg"]
                val = w["value"]
                v = val[0] if isinstance(val, list) else val
                if reg == "COLPM0-3":
                    pass
                elif reg in ("COLBK", "COLBK+COLPF2"):
                    c["BK"] = v
                    if reg == "COLBK+COLPF2":
                        c["PF2"] = v
                elif reg in ("COLPF0", "COLPF1", "COLPF2"):
                    c[reg] = v
    return c


def rgb(v):
    return CMAP.get(v, (255, 0, 255))


def main() -> int:
    outdir = Path(sys.argv[1])
    which = sys.argv[2] if len(sys.argv) > 2 else "play"
    ram = (outdir / f"ram_{which}.bin").read_bytes()
    shot = Image.open(outdir / f"screen_{which}.png").convert("RGB")
    ref = shot.crop((8, 0, 328, 216))
    rpx = ref.load()

    rows = K.build_row_table(ram[0x0500:0x0600])
    seq = K.row_lms_sequence(rows)
    counters = list(ram[0x3008:0x3011])
    cs2 = ram[0x2000:0x2400]
    cs4 = K.CHARSET_MODE4
    print("rows", [(r["row"], r["kind"], None if seq[i] is None else hex(seq[i]))
                   for i, r in enumerate(rows)])
    print("hscrol counters", counters, "mode", ram[0x04C6])

    img = Image.new("RGB", (320, 216))
    px = img.load()
    hsc_map = K.HSCROL_ROWS
    for r in range(27):
        kind = rows[r]["kind"]
        lms = seq[r]
        for ly in range(8):
            c = colours_at(r * 8 + ly)
            for x in range(320):
                if kind == "blank" or lms is None:
                    px[x, r * 8 + ly] = rgb(c["BK"])
                    continue
                if kind == "mode4":
                    hpx = 2 * counters[hsc_map[r]] if r in hsc_map else 0
                    bpos = x + hpx
                    col = (bpos // 8) % 40
                    addr = lms + col
                    code = ram[addr] if 0 <= addr < len(ram) else 0
                    glyph = code & 0x7F
                    byte = cs4[glyph * 8 + ly]
                    sub = (bpos % 8) // 2
                    ci = (byte >> (6 - 2 * sub)) & 3
                    if code & 0x80:
                        ci = 3 - ci
                    reg = ("BK", "PF0", "PF1", "PF2")[ci]
                else:  # mode2: one code line per row (reused on all 8 lines)
                    gx = x >> 3
                    addr = lms + (gx % 40)
                    code = ram[addr] if 0 <= addr < len(ram) else 0
                    on = (cs2[(code & 0x7F) * 8 + ly] >> (7 - (x & 7))) & 1
                    if code & 0x80:
                        on ^= 1
                    reg = "PF1" if on else "BK"
                px[x, r * 8 + ly] = rgb(c[reg])

    img.save(outdir / f"decode_{which}.png")
    same = diff = 0
    worst = {}
    for y in range(216):
        for x in range(320):
            if px[x, y] == rpx[x, y]:
                same += 1
            else:
                diff += 1
                worst[y // 8] = worst.get(y // 8, 0) + 1
    print(f"MATCH {same}/{same+diff} = {100*same/(same+diff):.2f}%")
    print("worst rows:", sorted(worst.items(), key=lambda kv: -kv[1])[:12])
    sheet = Image.new("RGB", (648, 216), (40, 40, 40))
    sheet.paste(img, (0, 0))
    sheet.paste(ref, (328, 0))
    sheet.save(outdir / f"side_{which}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
