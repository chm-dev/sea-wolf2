#!/usr/bin/env python3
"""LIVE Altirra colour probe — resolves the true RGB of each Atari GTIA colour
value by rendering a flat screen.

Method (task A of HANDOFF_NEXT_TMP): for each colour value V, disable the DLI
(NMIEN $D40E=0 so the game cannot re-programme the colour registers), write V to
every GTIA colour register (COLPM0-3 $D012-$D015, COLPF0-3 $D016-$D019, COLBK
$D01A), advance one frame, screenshot, and read the modal RGB of the 320x216
active area (x 8..327, y 0..215 of the 336x224 frame).

Register map verified live 2026-12 (see lead_probe_out/test_flat.py): writing V
to $D012..$D015 moves COLPM0..3, $D016..$D018 move COLPF0..2, $D019 moves
COLPF3, $D01A moves COLBK. GTIA ignores colour bit 0 (odd values alias the
preceding even value), so only even V are distinct.

usage: python tools/lead_colour_probe.py [outdir]
Writes lead_probe_out/colour_<VV>.png and lead_probe_out/colour_probe.json.
"""
from __future__ import annotations
import json
import sys
from collections import Counter
from io import BytesIO
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atari_profile_stage0 import AltirraBridge, find_token, run  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
NMIEN = 0xD40E
# every GTIA colour register, in address order
COLREGS = [0xD012, 0xD013, 0xD014, 0xD015,   # COLPM0-3
           0xD016, 0xD017, 0xD018, 0xD019,   # COLPF0-3
           0xD01A]                            # COLBK
# colour values to measure: the three unresolved + every CMAP colour + the
# object colours the palette search attributed ($2E sun, $90 text, $C4 green)
VALUES = [0x00, 0x04, 0x0C, 0x0E, 0x24, 0x2A, 0x2E,
          0x36, 0x38, 0x3A, 0x3C,
          0x90, 0x94, 0x96, 0x98,
          0x9A, 0x9C, 0x9E, 0xA0, 0xA2, 0xA4, 0xC4]


def main() -> int:
    outdir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "lead_probe_out"
    outdir.mkdir(parents=True, exist_ok=True)
    results = {}
    with AltirraBridge.from_token_file(find_token()) as a:
        ant0 = a.antic()
        nmien0 = ant0.get("NMIEN")
        print(f"NMIEN before probe: {nmien0}")
        a.hwpoke(NMIEN, 0x00)
        assert a.antic().get("NMIEN") == "$00", "failed to disable NMIEN"
        for v in VALUES:
            for r in COLREGS:
                a.hwpoke(r, v)
            run(a, 1)
            g = a.gtia()
            stuck = all(g.get(k) == f"${v:02x}" for k in
                        ("COLPM0", "COLPM1", "COLPM2", "COLPM3", "COLPF0",
                         "COLPF1", "COLPF2", "COLPF3", "COLBK"))
            shot = a.screenshot()
            (outdir / f"colour_{v:02X}.png").write_bytes(shot)
            im = Image.open(BytesIO(shot)).convert("RGB")
            crop = im.crop((8, 0, 328, 216))  # 320x216 active area
            cnt = Counter(list(crop.getdata()))
            (rgb, n), = cnt.most_common(1)
            frac = n / (320 * 216)
            results[f"${v:02X}"] = {
                "rgb": "#%02X%02X%02X" % rgb,
                "modal_pixels": n,
                "modal_fraction": round(frac, 4),
                "regs_stuck": stuck,
            }
            print(f"  ${v:02X}: #{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X} "
                  f"modal={n}/{320*216} ({frac:.1%}) regs_stuck={stuck}")
        # restore so the game resumes normally
        a.hwpoke(NMIEN, int(str(nmien0).lstrip("$"), 16) if nmien0 else 0xC0)
        run(a, 2)
        g2 = a.gtia()
        print("after restore, NMIEN:", a.antic().get("NMIEN"),
              "COLPF0:", g2.get("COLPF0"), "COLBK:", g2.get("COLBK"))
        a.close()
    (outdir / "colour_probe.json").write_text(json.dumps(results, indent=1) + "\n")
    print("wrote", outdir / "colour_probe.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())