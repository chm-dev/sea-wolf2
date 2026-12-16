#!/usr/bin/env python3
"""Isolated test: disable NMIEN, set all colour registers to a test value,
advance a frame, verify the registers stuck and the screen is flat."""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from atari_profile_stage0 import AltirraBridge, find_token, run
from PIL import Image
from collections import Counter
from io import BytesIO

NMIEN = 0xD40E
COLREGS = [0xD012, 0xD013, 0xD014, 0xD015,  # COLPM0-3 (disasm evidence)
           0xD016, 0xD017, 0xD018,          # COLPF0-2
           0xD019, 0xD01A]                  # COLPF3? / COLBK

TEST = 0x94  # sea blue, known anchor #00489D

with AltirraBridge.from_token_file(find_token()) as a:
    ant0 = a.antic()
    print("NMIEN before:", ant0.get("NMIEN"))
    a.hwpoke(NMIEN, 0x00)
    ant1 = a.antic()
    print("NMIEN after poke 0:", ant1.get("NMIEN"))
    # set all colour regs to TEST
    for r in COLREGS:
        a.hwpoke(r, TEST)
    run(a, 1)
    g = a.gtia()
    print("GTIA after set+frame:")
    for k in ("COLPM0", "COLPM1", "COLPM2", "COLPM3", "COLPF0", "COLPF1",
              "COLPF2", "COLPF3", "COLBK"):
        print(f"  {k}: {g.get(k)}")
    ant2 = a.antic()
    print("NMIEN after frame:", ant2.get("NMIEN"))
    shot = a.screenshot()
    p = Path("lead_probe_out") / "test_flat_94.png"
    p.write_bytes(shot)
    im = Image.open(BytesIO(shot)).convert("RGB")
    print("screenshot size:", im.size)
    # active area x 8..327, y 0..215
    crop = im.crop((8, 0, 328, 216))
    cnt = Counter(crop.getdata())
    print("top colours in active area:")
    for rgb, n in cnt.most_common(6):
        print(f"  #{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}: {n}")
    # restore NMIEN
    a.hwpoke(NMIEN, 0xC0)
    a.close()