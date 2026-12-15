#!/usr/bin/env python3
"""Emit the Seawolf II DLI / raster event table used by Stage 0 (JSON).

Combines the fixed display-list / DLI-chain structure with live play RAM values
(dumped from Altirra) and the live visible band transitions measured from the
Atari screenshots.  This is a Stage-0 summary, not the final display model.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atari_profile_stage0 import (  # noqa: E402
    DATA, AltirraBridge, boot, find_token, press_consol, run,
)

# DLI chain as instantiated in play: (index, screen line of the DLI, handler,
# data read by the handler).  Lines are relative to the 216-line active screen;
# the DLI flags are at the end of the display-list rows listed in PORTING_PLAN.
# Visible (post-WSYNC) COLBK transition lines are the live screenshot values.
DLI_PLAN = [
    (0, 24, 0x13F0), (1, 32, 0x140C), (2, 40, 0x1428), (3, 48, 0x1453),
    (4, 72, 0x14A7), (5, 88, 0x153F), (6, 104, 0x14A7), (7, 120, 0x14A7),
    (8, 136, 0x1573), (9, 152, 0x14EB), (10, 168, 0x1505),
    (11, 184, 0x14A7), (12, 200, 0x1522),
]
# Visible COLBK transitions measured at x=8 of a play capture (active y).
VISIBLE_COLBK = {0: 26, 1: 34, 2: 42, 3: 53, 5: 90, 8: 138}
WAVES = [
    # slot, DLI that loads its HSCROL, screen rows it scrolls
    (0, 3, [7, 8]), (1, 4, [9, 10]), (2, 5, [11, 12]),
    (3, 6, [13, 14]), (4, 7, [15, 16]), (5, 8, [17, 18]),
    (7, 9, [21, 22]), (8, 11, [23, 24]),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token")
    ap.add_argument("--out", default=str(DATA / "atari_raster_events.json"))
    args = ap.parse_args()
    with AltirraBridge.from_token_file(args.token or find_token()) as a:
        boot(a)
        press_consol(a, "start")
        run(a, 20)
        ram = a.memdump(0, 0x10000)
        colors = list(ram[0x1F6A:0x1F76])
        tables = list(ram[0x15B2:0x15B8])
        color4 = ram[0x02C8]
        chbas = ram[0x02F4]
        chain_hi = list(ram[0x15B8:0x15C6])
        chain_lo = list(ram[0x15C6:0x15D4])
        scroll = list(ram[0x3008:0x3011])
        a.consol()
    events = []
    for idx, line, handler in DLI_PLAN:
        ev = {"dli": idx, "line": line, "handler": f"${handler:04X}",
              "visible_colbk_line": VISIBLE_COLBK.get(idx), "writes": []}
        if handler == 0x13F0:
            ev["writes"].append({"reg": "COLBK", "value": colors[9], "src": "$1F73"})
        elif handler == 0x140C:
            ev["writes"].append({"reg": "COLBK", "value": colors[10], "src": "$1F74"})
        elif handler == 0x1428:
            ev["writes"].append({"reg": "COLPM0-3", "value": colors[0:4], "src": "$1F6A"})
            ev["writes"].append({"reg": "COLBK", "value": colors[11], "src": "$1F75"})
        elif handler == 0x1453:
            ev["writes"] += [
                {"reg": "COLPF1", "value": colors[5], "src": "$1F6F"},
                {"reg": "HPOSP0-3", "value": list(ram[0x302F:0x3033]), "src": "$302F"},
                {"reg": "COLPF0", "value": colors[4], "src": "$1F6E"},
                {"reg": "COLPF2", "value": colors[6], "src": "$1F70"},
                {"reg": "COLBK", "value": tables[0], "src": "$15B2"},
                {"reg": "HSCROL", "value": scroll[0], "src": "$3008[0]"},
            ]
        elif handler == 0x14A7:
            slot = {4: 1, 6: 3, 7: 4, 11: 8}[idx]
            ev["writes"].append({"reg": "HSCROL", "value": scroll[slot], "src": f"$3008[{slot}]"})
        elif handler == 0x153F:
            ev["writes"] += [
                {"reg": "HSCROL", "value": scroll[2], "src": "$3008[2]"},
                {"reg": "COLBK", "value": tables[1], "src": "$15B3"},
            ]
        elif handler == 0x1573:
            ev["writes"] += [
                {"reg": "HSCROL", "value": scroll[5], "src": "$3008[5]"},
                {"reg": "COLBK+COLPF2", "value": tables[2], "src": "$15B4"},
            ]
        elif handler == 0x14EB:
            ev["writes"] += [
                {"reg": "CHBASE", "value": 0x20, "src": "immediate"},
                {"reg": "HSCROL", "value": scroll[7], "src": "$3009[6] = $300F = player0 $3008[7]"},
            ]
        elif handler == 0x1505:
            ev["writes"] += [
                {"reg": "CHBASE", "value": 0x38, "src": "immediate"},
                {"reg": "COLPF2", "value": colors[6], "src": "$1F70"},
                {"reg": "COLPF1", "value": tables[4], "src": "$15B6"},
            ]
        elif handler == 0x1522:
            ev["writes"] += [
                {"reg": "CHBASE", "value": 0x20, "src": "immediate"},
                {"reg": "COLPF2", "value": tables[3], "src": "$15B5"},
                {"reg": "COLPF1", "value": tables[5], "src": "$15B7"},
            ]
        events.append(ev)
    trace_path = DATA / "atari_raster_play.json"
    trace_summary = None
    if trace_path.exists():
        tr = json.loads(trace_path.read_text(encoding="utf-8"))
        frames = tr["trace"]
        rows = tr["hscrol_rows"]
        trace_summary = {"frames": len(frames), "rows": []}
        for i, r in enumerate(rows):
            vals = [f["lms"][i] for f in frames]
            if r["slot"] == 0:
                vals = [f["lms"][i] for f in frames if f["f"] >= 0]
            trace_summary["rows"].append({
                **r,
                "lms_min": min(vals), "lms_max": max(vals),
                "lms_changes": sum(1 for x, y in zip(vals, vals[1:]) if x != y),
            })
    payload = {
        "description": "Seawolf II display-list / DLI raster events, live play values",
        "play_screen": {"lines": 216, "rows": 27, "cell": 8,
                        "rows": ["blank"] * 3 + ["mode4"] * 16 + ["mode2"] * 2 +
                                ["mode4"] * 4 + ["mode2"] * 2},
        "vbi_state": {
            "note": "OS VBI restores COLBK from COLOR4 shadow $02C8 and CHBASE from CHBAS shadow $02F4",
            "color4_shadow": color4, "color4_value": colors[8],
            "chbase_shadow": chbas, "color0_4_shadows": list(ram[0x02C4:0x02C9]),
        },
        "palette_table_1F6A": colors,
        "table_15B2": tables,
        "dli_chain_15B8_15C6": {"hi": chain_hi, "lo": chain_lo},
        "events": events,
        "hscrol_waves": [
            {"slot": s, "loaded_by_dli": d, "screen_rows": rows} for s, d, rows in WAVES
        ],
        "trace_summary": trace_summary,
    }
    Path(args.out).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
