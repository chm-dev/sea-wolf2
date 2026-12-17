#!/usr/bin/env python3
"""check_palette_gate.py - real Mesen frame palette/band gate.

Opens a real 256x240 Mesen screenshot (mesen_take_screenshot, paused +
frame-stepped) and the Atari reference capture, measures the modal RGB of
every active scanline (NES y 8..223), and verifies the approved palette
allocation (2026-12-16):
  sky    all Atari 0x36/0x38/0x3A/0x3C -> NES 0x17 = (153,78,0)
  hills  0xC4 -> 0x0A = (0,82,0), sun 0x2E -> 0x38 = (228,229,148),
         clouds 0x0C -> 0x3D = (184,184,184)
  water  0x94 -> 0x01 = (0,42,136), 0x96 -> 0x11 = (21,95,217),
         0x98 -> 0x21 = (100,176,255) = universal backdrop
  other  gold 0x27, grey 0x2D, brown 0x07, black 0x0D (see docs/
         STAGE3_DISPLAY.md SS12)
The NES scene is at y=8..223 (Atari active 320x216 at the same rows).  Also
writes a side-by-side (Atari crop x8..327 | NES active) and pixel-diff
statistics against the nearest-neighbour-resampled Atari capture.

usage: python tools/check_palette_gate.py --name title \
         --nes shots/gates/title_palette/nes_title.png \
         --atari shots/recon/atari_title_attract.png \
         [--out-dir shots/gates/title_palette]
       python tools/check_palette_gate.py --name play ... (atari_play_idle.png)
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from collections import Counter
from pathlib import Path

from PIL import Image

warnings.filterwarnings("ignore", category=DeprecationWarning)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import CMAP  # noqa: E402  (Atari GTIA value -> measured RGB)
from gen_nes_display import GTIA_TO_NES  # noqa: E402  (approved GTIA -> NES map)

# Measured Mesen master palette entries used by the approved allocation.
MESEN = {
    0x01: (0x00, 0x2A, 0x88), 0x07: (0x56, 0x1D, 0x00), 0x0A: (0x00, 0x52, 0x00),
    0x0D: (0x00, 0x00, 0x00), 0x11: (0x15, 0x5F, 0xD9), 0x17: (0x99, 0x4E, 0x00),
    0x21: (0x64, 0xB0, 0xFF), 0x27: (0xEA, 0x9E, 0x22), 0x2D: (0x4F, 0x4F, 0x4F),
    0x3D: (0xB8, 0xB8, 0xB8),
}
RGB2NES = {v: k for k, v in MESEN.items()}
HEX = {k: "%02X%02X%02X" % v for k, v in MESEN.items()}
# active-row ranges (0-based NES y == 8 + active row).  The HUD is streamed
# into visible rows 24/25 (NES y 200..215); its ink is dense enough that rows
# 207 and 215 have BLACK as their per-row modal, so the light-water per-row
# check stops above the HUD (rows 0..191 = NES y 8..199) and the band's
# aggregate modal is checked over the full 138..223 range.
BANDS = {
    "sky":      (0, 33, 0x17),
    "hills":    (34, 44, None),          # 0x0A/0x17/0x27/0x3D; cloud caps above
    "dark":     (45, 81, 0x01),
    "mid":      (82, 129, 0x11),
    "light":    (130, 215, 0x21),
}


def row_modal(im, x0, x1, y):
    return Counter(im.crop((x0, y, x1, y + 1)).getdata()).most_common(1)[0][0]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", choices=("title", "play"), required=True)
    ap.add_argument("--nes", required=True)
    ap.add_argument("--atari", required=True)
    ap.add_argument("--out-dir", default="shots/gates/title_palette")
    args = ap.parse_args()
    out_dir = ROOT / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    nes = Image.open(ROOT / args.nes).convert("RGB")
    atari = Image.open(ROOT / args.atari).convert("RGB")
    checks = []

    def check(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(("PASS" if ok else "FAIL") + f"  {name}  {detail}")

    check("NES frame is 256x240", nes.size == (256, 240), f"{nes.size}")
    # Atari active 320x216: captures are 336x224 with 8-px side borders.
    if atari.size == (336, 224):
        atari_active = atari.crop((8, 0, 328, 216))
    elif atari.size == (320, 216):
        atari_active = atari.copy()
    else:
        raise SystemExit(f"unexpected Atari reference size {atari.size}")
    nes_active = nes.crop((0, 8, 256, 224))          # 256x216, NES y 8..223

    # ---- per-row modal RGB over the active area -------------------------
    rows = []
    modes = []
    for r in range(216):
        m = row_modal(nes_active, 0, 256, r)
        modes.append(m)
        rows.append({"nes_y": r + 8, "rgb": "%02X%02X%02X" % m,
                     "nes_index": RGB2NES.get(m)})
    transitions = []
    prev = None
    for r, m in enumerate(modes):
        if m != prev:
            transitions.append({"nes_y": r + 8, "rgb": "%02X%02X%02X" % m,
                                "nes_index": RGB2NES.get(m)})
            prev = m
    print("modal-row transitions (NES y : RGB -> NES index):")
    for t in transitions:
        print(f"  y={t['nes_y']:3d}  #{t['rgb']}  "
              f"0x{t['nes_index']:02X}" if t["nes_index"] is not None else
              f"  y={t['nes_y']:3d}  #{t['rgb']}  (not a palette colour)")

    # ---- band checks ----------------------------------------------------
    sky_bad = [r["nes_y"] for r in rows
               if 0 <= r["nes_y"] - 8 <= 33 and r["rgb"] != HEX[0x17]]
    check("sky y 8-41 modal = 0x17 (153,78,0)", not sky_bad,
          f"rows with other modal: {sky_bad[:8]}" if sky_bad else "34 rows")
    cnt = Counter()
    for r in range(216):
        cnt.update(nes_active.crop((0, r, 256, r + 1)).getdata())
    hills_band = Counter()
    for r in range(34, 45):
        hills_band.update(nes_active.crop((0, r, 256, r + 1)).getdata())
    for idx in (0x0A, 0x27):
        check(f"hills band y 42-52 shows 0x{idx:02X} #{HEX[idx]}",
              hills_band[MESEN[idx]] > 0, f"{hills_band[MESEN[idx]]} px")
    # cloud/snow caps 0x3D: report the exact rows instead of assuming y42-52
    cloud_rows = [r + 8 for r in range(216)
                  if any(nes_active.getpixel((x, r)) == MESEN[0x3D]
                         for x in range(256))]
    cloud_px = sum(1 for r in range(216) for x in range(256)
                   if nes_active.getpixel((x, r)) == MESEN[0x3D])
    # user skyline edit: the orange horizon band (0x27) must be visible in the
    # hills band rows 40-44 (NES y 48-52), not folded away
    horizon_px = sum(1 for r in range(40, 45) for x in range(256)
                     if nes_active.getpixel((x, r)) == MESEN[0x27])
    check("orange horizon 0x27 present in rows 40-44", horizon_px > 0,
          f"{horizon_px} px")
    check("cloud caps 0x3D #B8B8B8 present in the sky/hills band",
          cloud_px > 0 and cloud_rows and cloud_rows[0] >= 8 and cloud_rows[-1] <= 52,
          f"{cloud_px} px at NES y {cloud_rows[0]}..{cloud_rows[-1]}" if cloud_rows else "absent")
    check("hills band y 42-52 shows no water colour before y 53",
          not any(hills_band[MESEN[i]] for i in (0x01, 0x11, 0x21)),
          f"water px in y42-52: {sum(hills_band[MESEN[i]] for i in (0x01,0x11,0x21))}")
    check("hills band y 42-52 still shows sky 0x17", hills_band[MESEN[0x17]] > 0,
          f"{hills_band[MESEN[0x17]]} px")
    for band, (lo, hi, idx) in (("dark", (45, 81, 0x01)),
                                ("mid", (82, 129, 0x11))):
        bad = [r["nes_y"] for r in rows
               if lo <= r["nes_y"] - 8 <= hi and r["rgb"] != HEX[idx]]
        check(f"water {band} y {lo+8}-{hi+8} modal = 0x{idx:02X} #{HEX[idx]}",
              not bad, f"rows with other modal: {bad[:8]}" if bad else f"{hi-lo+1} rows")
    # light water: per-row modal above the HUD (NES y 138..199); the HUD rows
    # 200..215 carry streamed text and are reported separately.  The band's
    # aggregate modal is also checked over the full 138..223.
    bad = [r["nes_y"] for r in rows
           if 130 <= r["nes_y"] - 8 <= 191 and r["rgb"] != HEX[0x21]]
    check("water light y 138-199 (above HUD) modal = 0x21 #64B0FF",
          not bad, f"rows with other modal: {bad[:8]}" if bad else "62 rows")
    agg = Counter()
    for r in range(130, 216):
        agg.update(nes_active.crop((0, r, 256, r + 1)).getdata())
    check("water light band y 138-223 aggregate modal = 0x21",
          agg.most_common(1)[0][0] == MESEN[0x21],
          "#%02X%02X%02X" % agg.most_common(1)[0][0])
    hud_rows = [r["nes_y"] for r in rows
                if r["nes_y"] >= 200 and r["rgb"] != HEX[0x21]]
    print("HUD rows 200-223 with non-backdrop modal (streamed text):",
          [(y, "%02X%02X%02X" % modes[y - 8]) for y in hud_rows])
    water_modes = {band: tuple(modes[lo]) for band, (lo, hi, idx) in BANDS.items()
                   if idx is not None and band in ("dark", "mid", "light")}
    check("three water blues distinct in the real frame",
          len(set(water_modes.values())) == 3,
          f"dark #{'%02X%02X%02X' % water_modes['dark']} mid "
          f"#{'%02X%02X%02X' % water_modes['mid']} light "
          f"#{'%02X%02X%02X' % water_modes['light']}")
    expected_modal = {"sky": 0x17, "dark": 0x01, "mid": 0x11, "light": 0x21}
    for band, idx in expected_modal.items():
        lo, hi, _ = BANDS[band]
        check(f"{band} band modal is the mapped colour 0x{idx:02X}",
              modes[(lo + hi) // 2] == MESEN[idx],
              f"#{'%02X%02X%02X' % modes[(lo + hi) // 2]} at y={(lo+hi)//2+8}")
    # all 10 allocated colours present somewhere in the active frame
    present = {}
    for idx, rgb in MESEN.items():
        present[f"{idx:02X}"] = cnt[rgb]
    missing = [k for k, v in present.items() if v == 0]
    check("all 10 allocated NES colours present in the active frame",
          not missing, f"missing: {missing}" if missing else
          "counts " + " ".join(f"{k}:{v}" for k, v in present.items()))
    check("title/HUD text ink 0x2D present", cnt[MESEN[0x2D]] > 0,
          f"{cnt[MESEN[0x2D]]} px")
    check("HUD ink / black 0x0D present", cnt[MESEN[0x0D]] > 0,
          f"{cnt[MESEN[0x0D]]} px")

    # ---- side-by-side + diff statistics ---------------------------------
    sep = 8
    side = Image.new("RGB", (atari_active.width + sep + nes_active.width, 216),
                     (32, 32, 32))
    side.paste(atari_active, (0, 0))
    side.paste(nes_active, (atari_active.width + sep, 0))
    side_path = out_dir / f"{args.name}_side_by_side.png"
    side.save(side_path)
    # diagnostic only (verification policy: percentages are not the gate):
    # nearest-resample the 320-wide Atari capture to 256 (the generator's
    # picture mapping x_atari=(5*x+2)//4) and compare *palette-normalised*
    # labels: each pixel is mapped to the approved NES index (Atari via its
    # measured CMAP RGB -> GTIA -> GTIA_TO_NES; NES via its 11 displayed
    # Mesen RGBs).  Raw RGB equality is ~0% because the Atari palette and the
    # Mesen palette differ, so the label match is the meaningful number.
    atari_lut = {}
    for g, rgb in CMAP.items():
        idx = GTIA_TO_NES.get(g)
        if idx is None:
            idx = min(MESEN, key=lambda k: sum((a - b) ** 2
                                               for a, b in zip(rgb, MESEN[k])))
        atari_lut[rgb] = idx
    cmap_items = list(CMAP.items())

    def atari_label(rgb):
        if rgb in atari_lut:
            return atari_lut[rgb]
        # nearest measured Atari colour for any stray pixel
        gg = min(cmap_items, key=lambda kv: sum((a - b) ** 2
                                                for a, b in zip(rgb, kv[1])))[0]
        return atari_lut[CMAP[gg]]

    def nes_label(rgb):
        for k, v in MESEN.items():
            if v == rgb:
                return k
        return min(MESEN, key=lambda k: sum((a - b) ** 2
                                            for a, b in zip(rgb, MESEN[k])))

    nes_lab = [[nes_label(nes_active.getpixel((x, r))) for x in range(256)]
               for r in range(216)]
    at_lab = [[atari_label(atari_active.getpixel((min(319, (5 * x + 2) // 4), r)))
               for x in range(256)] for r in range(216)]
    labmatch = sum(1 for r in range(216) for x in range(256)
                   if nes_lab[r][x] == at_lab[r][x])
    absdiff = 0
    for r in range(216):
        for x in range(256):
            a = atari_active.getpixel((min(319, (5 * x + 2) // 4), r))
            n = nes_active.getpixel((x, r))
            absdiff += abs(a[0] - n[0]) + abs(a[1] - n[1]) + abs(a[2] - n[2])
    band_stats = {}
    for band, (lo, hi, idx) in BANDS.items():
        ex = tot = 0
        for r in range(lo, hi + 1):
            for x in range(256):
                if nes_lab[r][x] == at_lab[r][x]:
                    ex += 1
                tot += 1
        band_stats[band] = {"rows": [lo + 8, hi + 8],
                            "label_match_pct": round(100.0 * ex / tot, 2)}
    diff_stats = {
        "method": "NES active 256x216 vs Atari active 320x216 nearest-"
                  "resampled to 256 via x_atari=(5*x+2)//4; palette-"
                  "normalised colour-label match (Atari CMAP RGB -> GTIA -> "
                  "GTIA_TO_NES; NES -> 11 displayed Mesen RGBs); diagnostic "
                  "only",
        "label_match_pct": round(100.0 * labmatch / (256 * 216), 2),
        "mean_abs_rgb_diff": round(absdiff / (256 * 216 * 3), 2),
        "bands": band_stats,
    }
    print("diff stats:", json.dumps(diff_stats))
    report = {
        "name": args.name, "nes": args.nes, "atari": args.atari,
        "active_rows": rows, "modal_transitions": transitions,
        "colours_present_px": present, "hills_band_px": {
            f"{i:02X}": hills_band[MESEN[i]] for i in sorted(MESEN)},
        "expected_mesen_rgb": {f"{k:02X}": HEX[k] for k in sorted(MESEN)},
        "checks": checks, "diff_stats": diff_stats,
        "side_by_side": str(side_path.relative_to(ROOT)),
    }
    (out_dir / f"bands_{args.name}.json").write_text(json.dumps(report, indent=1) + "\n")
    failed = [c for c in checks if not c["ok"]]
    print("PALETTE-GATE", args.name, "PASS" if not failed else f"FAIL ({len(failed)})")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
